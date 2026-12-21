"""HTTP client for the HA WhatsApp addon REST API.

This module provides :class:`WhatsAppApiClient`, an ``aiohttp``-based client
that communicates with the WhatsApp addon over its HTTP REST API.  Every
public method maps to one (or more) addon endpoints and follows the same
pattern:

1. Validate whether the target is on the whitelist.
2. Normalise the target to a valid WhatsApp JID via :meth:`ensure_jid`.
3. Delegate to a private ``*_internal`` helper that performs the actual
   HTTP request.
4. Retry on transient failures via :meth:`_send_with_retry`.

The client also manages an event-polling loop that calls a registered
callback whenever new messages arrive from the addon.

Example usage::

    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    await client.start_polling(interval=5)
    await client.send_message("491234567890", "Hello from HA!")
    await client.close()
"""

import asyncio
import contextlib
import json
import logging
import re
import time
from collections import deque
from collections.abc import AsyncGenerator
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .helpers import is_connection_or_dns_error, normalize_media_url
from .helpers import safe_text as _safe_text

_LOGGER = logging.getLogger(__name__)


class WhatsAppAuthError(HomeAssistantError):  # type: ignore[misc]
    """Raised when the API key is invalid."""


class WhatsAppRateLimitError(HomeAssistantError):  # type: ignore[misc]
    """Raised when the API is rate limited (429)."""


class WhatsAppApiClient:  # noqa: PLR0904 – many public API methods are intentional
    """Async HTTP client for the HA WhatsApp addon.

    This client wraps every HTTP endpoint exposed by the WhatsApp addon
    and provides a Pythonic interface for Home Assistant integrations.

    Attributes:
        host (str): Base URL of the addon, e.g. ``http://localhost:8066``.
        api_key (str | None): Optional API key sent in the
            ``X-Auth-Token`` header.
        session_id (str): Identifier of the WhatsApp session managed by the
            addon.  Defaults to ``"default"``.
        mask_sensitive_data (bool): When ``True``, phone numbers and message
            contents are partially masked in log output.
        whitelist (list[str]): Phone numbers / JIDs that are allowed to
            receive messages.  An empty list disables filtering.
        retry_attempts (int): Number of *extra* attempts after the first
            failure (0 = no retry).
        stats (dict[str, Any]): Running statistics updated after every
            send/receive operation.  Keys: ``sent``, ``received``,
            ``failed``, ``last_sent_message``, ``last_sent_target``,
            ``last_failed_message``, ``last_failed_target``,
            ``last_error_reason``, ``uptime``, ``version``, ``my_number``.
    """

    def __init__(
        self,
        host: str,
        api_key: str | None = None,
        session_id: str = "default",
        mask_sensitive_data: bool = False,
        whitelist: list[str] | None = None,
        recipient_aliases: dict[str, str] | None = None,
        config_url: str | None = None,
        ha_base_url: str | None = None,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        """Initialize the API client."""
        self.host = host.rstrip("/")
        self.config_url = config_url.rstrip("/") if config_url else self.host
        self.ha_base_url = ha_base_url
        self.api_key = api_key.strip() if api_key else None
        self.session_id = session_id
        self.mask_sensitive_data = mask_sensitive_data
        self.whitelist = whitelist or []
        self.recipient_aliases = recipient_aliases or {}
        self.retry_attempts = 2
        self.buttons_as_polls = False
        self._active_button_polls: dict[str, dict[str, Any]] = {}
        self._connected = False
        self._disconnect_reason: str | None = None
        self.stats: dict[str, Any] = {
            "sent": 0,
            "received": 0,
            "failed": 0,
            "last_sent_message": None,
            "last_sent_target": None,
            "last_failed_message": None,
            "last_failed_target": None,
            "last_error_reason": None,
            "uptime": 0,
            "version": None,
            "my_number": None,
        }
        self._callback: Any = None
        self._polling_task: asyncio.Task[Any] | None = None
        self._last_poll_successful_time: float = 0.0
        self._session: aiohttp.ClientSession | None = session
        self._owns_session: bool = session is None
        # Tracks IDs of messages sent by this HA integration so echoes can be
        # identified and blocked from firing whatsapp_message_received (loop guard).
        self._sent_message_ids: deque[str] = deque(maxlen=500)

    def _extract_error(self, text: str) -> str:
        """Extract a clean error message from a JSON response."""
        try:
            data = json.loads(text)
            return data.get("detail") or data.get("error") or text
        except (json.JSONDecodeError, AttributeError):
            return text

    def was_sent_by_ha(self, msg_id: str) -> bool:
        """Return True if this message ID was sent by this HA integration.

        Used to identify echoed messages and prevent them from re-firing
        whatsapp_message_received, which would cause automation loops.
        """
        return bool(msg_id) and msg_id in self._sent_message_ids

    def is_allowed(self, target: str) -> bool:
        """Check if a target JID is allowed by the whitelist."""
        # 'self'/'me' are resolved by ensure_jid() (explicit recipient_aliases
        # take precedence over the built-in shortcut) and then allowed below
        # via the my_number comparison. Do not blanket-allow here: an explicit
        # alias mapping "self" to a third party must still pass the whitelist.
        target_jid = self.ensure_jid(target)
        if target_jid and self.stats.get("my_number"):
            my_jid = self.ensure_jid(self.stats["my_number"])
            if my_jid and target_jid.split("@")[0] == my_jid.split("@")[0]:
                return True

        if not self.whitelist:
            return True

        # Normalize target for comparison
        if not target_jid:
            _LOGGER.warning("Could not normalize target '%s' to a valid JID", target)
            return False

        for allowed_entry in self.whitelist:
            allowed = allowed_entry.strip()
            if not allowed:
                continue

            # 1. Full JID comparison (contains @)
            if "@" in allowed:
                entry_jid = self.ensure_jid(allowed)
                if entry_jid and target_jid == entry_jid:
                    return True

            # 2. Group ID comparison (hyphenated, no @)
            elif "-" in allowed:
                # Remove spaces, but keep digits and hyphen
                clean_group = "".join(c for c in allowed if c.isdigit() or c == "-")
                if target_jid == f"{clean_group}@g.us":
                    return True

            # 3. Numeric / Phone comparison
            else:
                # Clean entry: remove +, spaces, and other non-digits
                clean_allowed = "".join(filter(str.isdigit, allowed))
                if clean_allowed and target_jid.split("@")[0] == clean_allowed:
                    return True

        _LOGGER.info(
            "Blocking outgoing message to non-whitelisted target: %s",
            self.mask(target),
        )
        return False

    def ensure_jid(self, target: str | None) -> str | None:
        """Ensure the target is a valid JID.

        Handles:
        - 'self' and 'me' keywords (resolves to bot's own JID)
        - Aliases defined in recipient_aliases
        - Full JIDs with @domain (@s.whatsapp.net, @lid, @g.us, @newsletter)
        - Device-qualified JIDs (strips :device suffix to prevent 479 smax-invalid)
        - Old-style group IDs with hyphen (creator-timestamp)
        - Modern numeric group IDs (16+ digits)
        - Phone numbers (strips formatting, trunk zeros, and device suffixes)
        """
        if not target:
            return target

        stripped = target.strip()
        if not stripped:
            return target

        target = stripped

        # Explicitly configured recipient_aliases take precedence over the
        # built-in 'self'/'me' shortcut, so a user mapping "self"/"me" to a
        # specific number is not silently overridden by the session JID.
        alias_value: Any = None
        if target in self.recipient_aliases:
            alias_value = self.recipient_aliases[target]
        elif target.lower() in ("self", "me"):
            for alias_key, configured in self.recipient_aliases.items():
                if str(alias_key).strip().lower() == target.lower():
                    alias_value = configured
                    break
        if alias_value is not None:
            target = str(alias_value).strip()
            if not target:
                return target
            if target.lower() in ("self", "me"):
                return self.get_my_jid()
        elif target.lower() in ("self", "me"):
            # Built-in 'self'/'me' alias for current bot session JID
            return self.get_my_jid()

        # If it already has an @, assume it's a full JID (e.g. standard, group, or lid)
        if "@" in target:
            # Clean leading +, spaces, parens
            clean_target = re.sub(r"[\s\(\)\+]", "", target)
            # Strip device suffix (e.g. "12345:5@s.whatsapp.net" or "9876:2@lid"):
            # recipient stanzas must use bare JIDs; device-qualified addressing is
            # rejected by the WhatsApp server with smax-invalid (479).
            clean_local, clean_domain = clean_target.rsplit("@", 1)
            # Only strip device suffix for individual JIDs (@s.whatsapp.net, @lid)
            # Group JIDs (@g.us) and Newsletters (@newsletter) must not be stripped
            # as they may contain colons or other characters that are part of the ID.
            if clean_domain in ("s.whatsapp.net", "lid"):
                clean_local = clean_local.split(":")[0]
            return f"{clean_local}@{clean_domain}"

        # Clean all non-digit characters, except hyphen for group IDs
        # We handle + and parens by just extracting digits and hyphens
        clean_target = re.sub(r"[\s\(\)\+]", "", target)

        # Strip device suffix if passed without @ (e.g. "12345:2" -> "12345")
        if ":" in clean_target:
            clean_target = clean_target.split(":")[0]

        # If it contains exactly one hyphen and both parts are numeric,
        # it's likely an old-style group ID (creator-timestamp)
        if "-" in clean_target:
            parts = clean_target.split("-")
            if len(parts) == 2 and all(p.isdigit() for p in parts):
                return f"{clean_target}@g.us"

        # Clean all non-digit characters for further analysis
        clean_number = "".join(filter(str.isdigit, clean_target))
        if not clean_number:
            return None

        # Handle European national trunk zero e.g. 490176... -> 49176...
        clean_number = re.sub(
            r"^(49|43|41|33|44|31|32|34|39|48)0(\d{8,})$", r"\1\2", clean_number
        )

        # Modern group IDs are typically 16-20 digits (much longer than phone numbers)
        # E.164 phone numbers are max 15 digits (including country code)
        if len(clean_number) >= 16:
            return f"{clean_number}@g.us"

        # Default: treat as phone number
        return f"{clean_number}@s.whatsapp.net"

    def mask(self, text: str) -> str:
        """Mask sensitive data if enabled."""
        if not self.mask_sensitive_data or not text:
            return text
        if len(text) <= 4:
            return "****"
        prefix = text[:3]
        suffix = text[-2:]
        return f"{prefix}****{suffix}"

    def _mask(self, text: str) -> str:
        """Deprecated: use mask()."""
        return self.mask(text)

    def _normalize_url(self, url: str) -> str:
        """Prepend HA base URL to relative URLs starting with '/'."""
        return normalize_media_url(url, self.ha_base_url)

    def _validate_target(self, number: str) -> str:
        """Validate that number is whitelisted and return resolved JID."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return target_jid

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float = 30.0,
        action_name: str = "request",
    ) -> Any:
        """Central request handler for addon API calls."""
        url = f"{self.host}{path if path.startswith('/') else f'/{path}'}"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        query_params = {"session_id": self.session_id}
        if params:
            query_params.update(params)

        async with (
            self._get_session() as session,
            session.request(
                method,
                url,
                json=json_data,
                headers=headers,
                params=query_params,
                timeout=aiohttp.ClientTimeout(total=timeout),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status == 429:
                raise WhatsAppRateLimitError("Too many requests (429)")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                raise HomeAssistantError(f"Failed to {action_name}: {error_msg}")

            # Try to return JSON if present, otherwise text
            content_type = resp.headers.get("Content-Type", "")
            if "application/json" in content_type:
                return await resp.json()
            try:
                return await resp.json()
            except Exception:
                return await resp.text()

    @contextlib.asynccontextmanager
    async def _get_session(self) -> AsyncGenerator[aiohttp.ClientSession, None]:
        """Get HTTP session, reusing self._session if open."""
        if self._session and not self._session.closed:
            yield self._session
        else:
            async with aiohttp.ClientSession() as session:
                yield session

    async def start_polling(self, interval: int = 2) -> None:
        """Start the polling loop."""
        if self._polling_task and not self._polling_task.done():
            return

        self._polling_enabled = True
        self._last_poll_successful_time = time.time()
        self._polling_task = asyncio.create_task(self._poll_loop(interval))
        _LOGGER.debug("Started polling loop with interval %ss", interval)

    async def stop_polling(self) -> None:
        """Stop the polling loop."""
        self._polling_enabled = False
        task = self._polling_task
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            self._polling_task = None
        _LOGGER.debug("Stopped polling loop")

    def ensure_polling(self, interval: int = 2) -> None:
        """Ensure the polling loop task is active and not stalled."""
        if not getattr(self, "_polling_enabled", False):
            return

        now = time.time()
        stalled_timeout = float(
            getattr(self, "_watchdog_timeout", max(90.0, interval * 5.0))
        )
        is_stalled = (
            self._last_poll_successful_time > 0
            and (now - self._last_poll_successful_time) > stalled_timeout
        )

        if self._polling_task is None or self._polling_task.done() or is_stalled:
            reason = (
                "task was None"
                if self._polling_task is None
                else (
                    "task was done"
                    if self._polling_task.done()
                    else f"polling stalled ({now - self._last_poll_successful_time:.1f}s > {stalled_timeout}s without successful poll)"
                )
            )
            _LOGGER.warning(
                "Event polling loop watchdog triggered (%s). Restarting polling loop...",
                reason,
            )
            if self._polling_task and not self._polling_task.done():
                self._polling_task.cancel()
            self._last_poll_successful_time = now
            self._polling_task = asyncio.create_task(self._poll_loop(interval))

    async def _poll_loop(self, interval: int) -> None:
        """Poll for new events."""
        url = f"{self.host}/events"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        while True:
            try:
                async with (
                    self._get_session() as session,
                    session.get(
                        url,
                        headers=headers,
                        params=params,
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as resp,
                ):
                    if resp.status == 200:
                        self._last_poll_successful_time = time.time()
                        try:
                            events = await resp.json()
                        except Exception as json_err:
                            _LOGGER.debug(
                                "Failed to decode events JSON payload: %s", json_err
                            )
                            events = None

                        if isinstance(events, list) and self._callback:
                            for event in events:
                                if not isinstance(event, dict):
                                    continue
                                if _LOGGER.isEnabledFor(logging.DEBUG):
                                    _LOGGER.debug("Received event: %s", event)
                                try:
                                    self._callback(event)
                                except Exception as cb_err:  # noqa: BLE001
                                    _LOGGER.error(
                                        "Error executing incoming event callback: %s",
                                        cb_err,
                                        exc_info=True,
                                    )
                    elif resp.status == 401:
                        await resp.text()
                        _LOGGER.error("Polling failed: Invalid API Key")
                        await asyncio.sleep(10)
                    elif resp.status == 429:
                        await resp.text()
                        _LOGGER.warning(
                            "Event polling rate limited (HTTP 429) by WhatsApp gateway, backing off for 15s..."
                        )
                        await asyncio.sleep(15)
                    else:
                        resp_text = await resp.text()
                        _LOGGER.debug(
                            "Polling received HTTP status %s: %s",
                            resp.status,
                            resp_text,
                        )
                        await asyncio.sleep(5)

            except asyncio.CancelledError:
                break
            except Exception as e:
                _LOGGER.debug("Polling error: %s", e)
                await asyncio.sleep(5)

            await asyncio.sleep(interval)

    async def start_session(self) -> None:
        """Start (or restart) the session negotiation."""
        url = f"{self.host}/session/start"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        max_attempts = 4
        retry_delay = 1
        for attempt in range(max_attempts):
            async with self._get_session() as session:
                try:
                    # We just fire and forget, or wait for 200 OK
                    async with session.post(
                        url,
                        headers=headers,
                        params=params,
                        timeout=aiohttp.ClientTimeout(total=20),
                    ) as resp:
                        if resp.status == 401:
                            raise HomeAssistantError("Invalid API Key")
                        if resp.status != 200:
                            body_text = await resp.text()
                            _LOGGER.error(
                                "Start session failed for session %s (HTTP %s): %s",
                                self.session_id,
                                resp.status,
                                body_text,
                            )
                            raise HomeAssistantError(
                                f"Start session failed (HTTP {resp.status}): {body_text}"
                            )
                        return
                except HomeAssistantError:
                    raise
                except Exception as e:
                    if attempt < max_attempts - 1 and is_connection_or_dns_error(e):
                        wait_time = min(retry_delay * (2**attempt), 16)
                        _LOGGER.warning(
                            "Failed to start session %s (%s). Retrying in %ss (attempt %d/%d)...",
                            self.session_id,
                            e,
                            wait_time,
                            attempt + 1,
                            max_attempts,
                        )
                        await asyncio.sleep(wait_time)
                    else:
                        _LOGGER.error(
                            "Failed to start session %s: %s", self.session_id, e
                        )
                        raise HomeAssistantError(f"Failed to start session: {e}") from e

    async def delete_session(self) -> None:
        """Delete the session (Logout/Reset)."""
        url = f"{self.host}/session"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.delete(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status == 401:
                        raise HomeAssistantError("Invalid API Key")
                    if resp.status != 200:
                        text = await resp.text()
                        raise HomeAssistantError(f"Addon error {resp.status}: {text}")
            except Exception as e:
                _LOGGER.error("Failed to delete session: %s", e)
                raise HomeAssistantError(f"Failed to delete session: {e}") from e
        return

    async def get_qr_code(self) -> str:
        """Get the QR code from the Addon."""
        url = f"{self.host}/qr"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        try:
            async with (
                self._get_session() as session,
                session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp,
            ):
                if resp.status == 401:
                    raise WhatsAppAuthError("Invalid API Key")
                if resp.status == 200:
                    data = await resp.json()
                    status = data.get("status", "")
                    qr = data.get("qr", "")
                    _LOGGER.debug(
                        "QR endpoint returned status=%s, qr_present=%s",
                        status,
                        bool(qr),
                    )

                    if status == "connected":
                        # Already connected, no QR needed
                        self._connected = True
                        _LOGGER.info(
                            "Addon reports already connected, no QR code needed"
                        )
                        return ""
                    if qr:
                        return str(qr)
                    if status in ("waiting", "waiting_for_qr"):
                        # QR not yet generated
                        _LOGGER.debug("Addon is still generating QR code")
                        return ""
                    _LOGGER.warning("QR endpoint payload status: %s", status)
                    return ""
                _LOGGER.warning("QR endpoint returned HTTP status %s", resp.status)
                return ""
        except (HomeAssistantError, WhatsAppAuthError):
            raise
        except Exception as e:
            _LOGGER.error("Error fetching QR from addon: %s", e)
            return ""

    async def request_pairing_code(self, phone_number: str) -> str:
        """Request a pairing code for phone number authentication."""
        url = f"{self.host}/session/pair"
        params = {"session_id": self.session_id}
        payload = {"phone_number": phone_number}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(
                    url,
                    json=payload,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status == 401:
                        raise WhatsAppAuthError("Invalid API Key")
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("status") == "already_connected" or data.get(
                            "connected"
                        ):
                            self._connected = True
                            if data.get("my_number"):
                                self.stats["my_number"] = data["my_number"]
                            return ""
                        return str(data.get("code", ""))
                    text = await resp.text()
                    raise HomeAssistantError(f"Failed to request pairing code: {text}")
            except HomeAssistantError:
                raise
            except Exception as e:
                _LOGGER.error("Failed to request pairing code: %s", e)
                raise HomeAssistantError(f"Failed to request pairing code: {e}") from e

    async def get_status(self) -> dict[str, Any]:
        """Fetch connection status from /status endpoint."""
        url = f"{self.host}/status"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 401:
                        raise WhatsAppAuthError("Invalid API Key")
                    if resp.status == 200:
                        return cast(dict[str, Any], await resp.json())
            except WhatsAppAuthError:
                raise
            except Exception as e:
                _LOGGER.debug("Failed to fetch status: %s", e)
        return {}

    async def connect(self) -> bool:
        """Check connection and validate Auth (Consolidated with get_stats)."""
        # We now rely on get_stats to update connectivity info
        stats = await self.get_stats()
        return bool(stats.get("connected", False))

    async def is_connected(self) -> bool:
        """Return if connected."""
        return self._connected

    @property
    def disconnect_reason(self) -> str | None:
        """Return the reason for the last disconnection, if any."""
        return self._disconnect_reason

    def get_device_info(self) -> DeviceInfo:
        """Return device information for HA."""
        name = f"WhatsApp ({self.session_id})"
        number = self.stats.get("my_number")
        if number and number != "Unknown":
            name = f"WhatsApp ({number})"

        return DeviceInfo(
            identifiers={(DOMAIN, self.session_id)},
            name=name,
            manufacturer="WhatsApp",
            model="WhatsApp API",
            sw_version=self.stats.get("version"),
            configuration_url=self.config_url,
        )

    def get_my_jid(self) -> str | None:
        """Return the JID for the current session."""
        number = self.stats.get("my_number")
        if not number:
            return None
        clean_num = str(number).strip()
        if not clean_num or clean_num.lower() == "unknown":
            return None
        if "@" in clean_num:
            local_part, domain = clean_num.rsplit("@", 1)
            return f"{local_part.split(':')[0]}@{domain}"
        return f"{clean_num.split(':')[0]}@s.whatsapp.net"

    def get_admin_jid(self) -> str | None:
        """Return the primary admin JID if configured in stats or options."""
        admins = self.stats.get("admin_numbers")
        if not admins:
            return None
        if isinstance(admins, list) and admins:
            raw_num = str(admins[0]).strip()
        elif isinstance(admins, str) and admins.strip():
            raw_num = admins.split(",")[0].strip()
        else:
            return None

        if not raw_num:
            return None
        if "@" in raw_num:
            local_part, domain = raw_num.rsplit("@", 1)
            clean_local = local_part.split(":")[0].strip()
            clean_domain = domain.strip().lower()
            if clean_local and clean_domain:
                return f"{clean_local}@{clean_domain}"
            return None
        clean = "".join(c for c in raw_num if c.isdigit())
        if not clean:
            return None
        return f"{clean}@s.whatsapp.net"

    async def get_stats(self) -> dict[str, Any]:
        """Fetch stats from the Addon."""
        url = f"{self.host}/stats"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        try:
            async with (
                self._get_session() as session,
                session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp,
            ):
                if resp.status == 401:
                    _LOGGER.error(
                        "Auth failed during stats fetch for session %s",
                        self.session_id,
                    )
                    raise WhatsAppAuthError("Invalid API Key")
                if resp.status == 429:
                    _LOGGER.warning(
                        "Stats fetch failed: Rate limited (429) for session %s",
                        self.session_id,
                    )
                    raise WhatsAppRateLimitError("Too many requests")
                if resp.status == 200:
                    data: dict[str, Any] = await resp.json()
                    self.stats.update(_safe_text(data))
                    # Also update connectivity bit
                    if "connected" in data:
                        self._connected = bool(data.get("connected", False))
                    else:
                        # Fallback check to /status if connected field missing
                        try:
                            status_res = await self.get_status()
                            self._connected = bool(status_res.get("connected", False))
                        except Exception:
                            self._connected = bool(self.stats.get("connected", False))
                    self._disconnect_reason = data.get("disconnect_reason")
                    return self.stats
                _LOGGER.warning(
                    "Stats fetch received unexpected HTTP status %s for session %s",
                    resp.status,
                    self.session_id,
                )
                self._connected = False
                self.stats["connected"] = False
        except (WhatsAppAuthError, WhatsAppRateLimitError):
            self._connected = False
            self.stats["connected"] = False
            raise
        except Exception as e:
            _LOGGER.debug("Failed to fetch stats: %s", e)
            # If we can't reach addon, mark disconnected
            self._connected = False
            self.stats["connected"] = False
        return self.stats

    async def get_chats(self) -> dict[str, Any]:
        """Fetch chats and groups from the Addon."""
        url = f"{self.host}/chats"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with self._get_session() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status == 200:
                        raw_data = await resp.json()
                        if isinstance(raw_data, list):
                            groups = [
                                c
                                for c in raw_data
                                if isinstance(c, dict) and "@g.us" in c.get("jid", "")
                            ]
                            return {
                                "total_chats": len(raw_data),
                                "groups": groups,
                                "initial_chats_received": True,
                            }
                        if isinstance(raw_data, dict):
                            return raw_data
                    if resp.status == 429:
                        _LOGGER.debug("Fetch chats rate limited by addon cooldown")
                    else:
                        _LOGGER.warning("Fetch chats failed: status %s", resp.status)
            except Exception as e:
                _LOGGER.error("Failed to fetch chats: %s", e, exc_info=True)
        return {"total_chats": 0, "groups": [], "initial_chats_received": False}

    async def get_health(self) -> dict[str, Any]:
        """Fetch health status from the Addon."""
        url = f"{self.host}/health"
        async with self._get_session() as session:
            try:
                async with session.get(
                    url,
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status == 200:
                        return cast(dict[str, Any], await resp.json())
                    return {"status": "unreachable", "details": f"HTTP {resp.status}"}
            except Exception as e:
                _LOGGER.debug("Health check failed: %s", e)
                return {"status": "unreachable", "details": str(e)}

    async def get_dashboard(self) -> dict[str, Any]:
        """Fetch dashboard data from the Addon (includes passkeyDetected)."""
        url = f"{self.host}/api/dashboard"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with self._get_session() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        return cast(dict[str, Any], await resp.json())
                    _LOGGER.debug("Dashboard fetch returned status %s", resp.status)
            except Exception as e:
                _LOGGER.debug("Failed to fetch dashboard: %s", e)
        return {}

    async def get_passkey_status(self) -> dict[str, Any]:
        """Poll the /passkey/status endpoint during the passkey ceremony waiting step.

        Returns a dict with keys:
            passkeyDetected (bool): Ceremony still active.
            passkeyWaiting (bool): Waiting for phone approval.
            isConnected (bool): Session connected (ceremony complete).
        """
        url = f"{self.host}/passkey/status"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=8),
                ) as resp:
                    if resp.status == 200:
                        return cast(dict[str, Any], await resp.json())
                    _LOGGER.debug("Passkey status returned %s", resp.status)
            except Exception as e:
                _LOGGER.debug("Passkey status fetch failed: %s", e)
        return {"passkeyDetected": False, "passkeyWaiting": False, "isConnected": False}

    async def get_debug_info(self) -> dict[str, Any]:
        """Fetch full debug report from the addon."""
        url = f"{self.host}/api/debug/download"
        params = {"session_id": self.session_id}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        return cast(dict[str, Any], await resp.json())
            except Exception as e:
                _LOGGER.error("Failed to fetch debug info: %s", e)
        return {}

    def register_callback(self, callback: Any) -> None:
        """Register a callback."""
        self._callback = callback

    async def send_message(
        self,
        number: str,
        message: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send message via Addon (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_message_internal,
                target_jid,
                message,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_message_internal(
        self,
        number: str,
        message: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send message logic."""
        url = f"{self.host}/send_message"
        params = {"session_id": self.session_id}
        if number.endswith("@newsletter"):
            quoted_message_id = None
            expiration = None
        payload: dict[str, Any] = {
            "number": number,
            "message": message,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = message
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send: {error_msg}")

            result = await resp.json()

            msg_id = str(result.get("id", ""))
            # Track sent message ID to identify echoes and prevent automation loops.
            if msg_id:
                self._sent_message_ids.append(msg_id)
            # Local fallback increment (stats will update on next poll)
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = message
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def _send_with_retry(self, func: Any, *args: Any, **kwargs: Any) -> Any:
        """Helper to retry API calls with exponential backoff."""
        last_error: Exception | None = None
        for attempt in range(self.retry_attempts + 1):
            try:
                return await func(*args, **kwargs)
            except WhatsAppAuthError:
                raise
            except Exception as e:
                # 479 / smax-invalid is a deterministic server rejection of
                # the stanza (typically malformed JID, e.g. device suffix on
                # recipient, or stale device session in the addon).
                # Retrying the identical payload immediately will never
                # succeed and only burns time / log noise.
                error_text = str(e)
                # Transport/DNS/timeout errors are transient even if their
                # message incidentally contains "479"/"smax" (e.g. a phone
                # number or id in the URL); never fail fast on those.
                is_transport_error = isinstance(
                    e, (TimeoutError, OSError, aiohttp.ClientError)
                ) or is_connection_or_dns_error(e)
                # Word-boundary match so "479" inside a longer digit string
                # (phone number/id) does not trigger the deterministic path.
                is_deterministic_479 = bool(
                    re.search(r"\b479\b", error_text)
                    or re.search(r"smax-invalid|\bsmax\b", error_text, re.IGNORECASE)
                )
                if is_deterministic_479 and not is_transport_error:
                    _LOGGER.error(
                        "WhatsApp server rejected message stanza (479 "
                        "smax-invalid) for target %s: %s. This indicates "
                        "malformed addressing (e.g. device-qualified or "
                        "LID/PN-mismatched JID) or a stale linked-device "
                        "session in the addon; not retrying identical "
                        "payload. Relink the device / update the addon "
                        "if this persists.",
                        self.mask(str(args[0])) if args else "?",
                        e,
                    )
                    raise
                last_error = e
                # Check for rate limiting
                if "429" in str(e):
                    # For 429, we wait longer
                    wait_time = 15 * (attempt + 1)
                    _LOGGER.warning(
                        "WhatsApp API rate limited (429). "
                        "Waiting %ss before retry %s/%s",
                        wait_time,
                        attempt + 1,
                        self.retry_attempts,
                    )
                    await asyncio.sleep(wait_time)
                    continue

                if attempt < self.retry_attempts:
                    # Exponential backoff: 1s, 2s, 4s...
                    wait_time = 2**attempt
                    _LOGGER.warning(
                        "Attempt %s failed to send WhatsApp message: %s. "
                        "Retrying in %ss...",
                        attempt + 1,
                        e,
                        wait_time,
                    )
                    await asyncio.sleep(wait_time)
                else:
                    _LOGGER.error(
                        "All %s attempts failed to send WhatsApp message: %s",
                        self.retry_attempts + 1,
                        e,
                    )

        if last_error:
            raise last_error

        return None

    async def close(self) -> None:
        """Close session if owned."""
        if self._owns_session and self._session and not self._session.closed:
            await self._session.close()
            self._session = None
        await self.stop_polling()

    async def send_poll(
        self,
        number: str,
        question: str,
        options: list[str],
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        allow_multiple_responses: bool = False,
    ) -> str:
        """Send a poll (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")

        if not options or not isinstance(options, list):
            raise HomeAssistantError("WhatsApp polls require a list of voting options.")
        cleaned_options = [str(opt).strip() for opt in options if str(opt).strip()]
        if len(cleaned_options) < 2:
            raise HomeAssistantError(
                "WhatsApp polls require at least 2 voting options (maximum 12). "
                "If you need a single confirmation button, provide at least two "
                "distinct choices."
            )
        if len(cleaned_options) > 12:
            raise HomeAssistantError("WhatsApp polls support a maximum of 12 options.")
        if len(set(cleaned_options)) != len(cleaned_options):
            raise HomeAssistantError(
                "WhatsApp polls require unique voting options. "
                "Duplicate options are not supported by WhatsApp."
            )

        return cast(
            str,
            await self._send_with_retry(
                self._send_poll_internal,
                target_jid,
                question,
                cleaned_options,
                quoted_message_id,
                expiration,
                allow_multiple_responses,
            ),
        )

    async def _send_poll_internal(
        self,
        number: str,
        question: str,
        options: list[str],
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        allow_multiple_responses: bool = False,
    ) -> str:
        """Internal send poll logic."""
        url = f"{self.host}/send_poll"
        payload: dict[str, Any] = {
            "number": number,
            "name": question,
            "question": question,
            "options": options,
            "selectableCount": 0 if allow_multiple_responses else 1,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Poll: {question}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send poll: {error_msg}")

            result = await resp.json()

            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Poll: {question}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_image(
        self,
        number: str,
        image_url: str,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send an image (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_image_internal,
                target_jid,
                image_url,
                caption,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_image_internal(
        self,
        number: str,
        image_url: str,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send image logic."""
        url = f"{self.host}/send_image"
        if number.endswith("@newsletter"):
            quoted_message_id = None
            expiration = None
        payload: dict[str, Any] = {
            "number": number,
            "url": self._normalize_url(image_url),
            "caption": caption,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = (
                    "Image" if not caption else f"Image: {caption}"
                )
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send image: {error_msg}")

            result = await resp.json()

            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = "Image Sent"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_document(
        self,
        number: str,
        url: str,
        file_name: str | None = None,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        mimetype: str | None = None,
    ) -> str:
        """Send a document (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_document_internal,
                target_jid,
                url,
                file_name,
                caption,
                quoted_message_id,
                expiration,
                mimetype,
            ),
        )

    async def _send_document_internal(
        self,
        number: str,
        url: str,
        file_name: str | None = None,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        mimetype: str | None = None,
    ) -> str:
        """Internal send document logic."""
        api_url = f"{self.host}/send_document"
        payload: dict[str, Any] = {
            "number": number,
            "url": self._normalize_url(url),
            "fileName": file_name,
            "caption": caption,
        }
        if mimetype is not None:
            payload["mimetype"] = mimetype
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=300),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = (
                    f"Document: {file_name or 'unnamed'}"
                )
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send document: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Document: {file_name or 'unnamed'}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_video(
        self,
        number: str,
        url: str,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        seconds: int | None = None,
    ) -> str:
        """Send a video (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_video_internal,
                target_jid,
                url,
                caption,
                quoted_message_id,
                expiration,
                seconds,
            ),
        )

    async def _send_video_internal(
        self,
        number: str,
        url: str,
        caption: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        seconds: int | None = None,
    ) -> str:
        """Internal send video logic."""
        api_url = f"{self.host}/send_video"
        payload: dict[str, Any] = {
            "number": number,
            "url": self._normalize_url(url),
            "caption": caption,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        if seconds is not None:
            payload["seconds"] = seconds
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=60),  # Longer timeout for video
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Video: {caption or 'unnamed'}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send video: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Video: {caption or 'unnamed'}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_audio(
        self,
        number: str,
        url: str,
        ptt: bool = False,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        seconds: int | None = None,
    ) -> str:
        """Send audio (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_audio_internal,
                target_jid,
                url,
                ptt,
                quoted_message_id,
                expiration,
                seconds,
            ),
        )

    async def _send_audio_internal(
        self,
        number: str,
        url: str,
        ptt: bool = False,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
        seconds: int | None = None,
    ) -> str:
        """Internal send audio logic."""
        api_url = f"{self.host}/send_audio"
        payload: dict[str, Any] = {
            "number": number,
            "url": self._normalize_url(url),
            "ptt": ptt,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        if seconds is not None:
            payload["seconds"] = seconds
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=60),  # Longer timeout for audio
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = "Voice Note" if ptt else "Audio"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send audio: {error_msg}")

            result = await resp.json()

            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = "Voice Note" if ptt else "Audio"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def revoke_message(
        self,
        number: str,
        message_id: str,
        from_me: bool = True,
    ) -> str:
        """Revoke (delete) a message."""
        if not message_id:
            raise HomeAssistantError("Missing message_id for revoke_message.")
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._revoke_message_internal, target_jid, message_id, from_me
            ),
        )

    async def _revoke_message_internal(
        self,
        number: str,
        message_id: str,
        from_me: bool = True,
    ) -> str:
        """Internal revoke message logic."""
        api_url = f"{self.host}/revoke_message"
        payload: dict[str, Any] = {
            "number": number,
            "message_id": message_id,
            "messageId": message_id,
            "fromMe": from_me,
        }
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                raise HomeAssistantError(f"Failed to revoke message: {error_msg}")

            result = await resp.json()
            return str(result.get("id", message_id))

    async def edit_message(
        self,
        number: str,
        message_id: str,
        new_content: str,
    ) -> str:
        """Edit a message."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._edit_message_internal, target_jid, message_id, new_content
            ),
        )

    async def _edit_message_internal(
        self,
        number: str,
        message_id: str,
        new_content: str,
    ) -> str:
        """Internal edit message logic."""
        api_url = f"{self.host}/edit_message"
        payload: dict[str, Any] = {
            "number": number,
            "message_id": message_id,
            "messageId": message_id,
            "new_content": new_content,
            "newText": new_content,
        }
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                raise HomeAssistantError(f"Failed to edit message: {error_msg}")

            result = await resp.json()
            return str(result.get("id", message_id))

    async def send_location(
        self,
        number: str,
        latitude: float,
        longitude: float,
        name: str | None = None,
        address: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a location (with retry)."""
        if latitude is None or longitude is None:
            raise HomeAssistantError("Missing latitude or longitude for send_location.")
        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (ValueError, TypeError) as err:
            raise HomeAssistantError(
                f"Invalid coordinates for send_location: "
                f"latitude={latitude}, longitude={longitude}"
            ) from err
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_location_internal,
                target_jid,
                latitude,
                longitude,
                name,
                address,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_location_internal(
        self,
        number: str,
        latitude: float,
        longitude: float,
        name: str | None = None,
        address: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send location logic."""
        url = f"{self.host}/send_location"
        payload: dict[str, Any] = {
            "number": number,
            "latitude": latitude,
            "longitude": longitude,
            "degreesLatitude": latitude,
            "degreesLongitude": longitude,
            "title": name,
            "name": name,
            "description": address,
            "address": address,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Location: {name or 'Pinned'}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send location: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Location: {name or 'Pinned'}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_event(
        self,
        number: str,
        name: str,
        description: str | None = None,
        date: str | None = None,
        location: str | dict[str, Any] | None = None,
        join_link: str | None = None,
        is_canceled: bool | None = False,
        expiration: int | None = None,
    ) -> str:
        """Send an event (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_event_internal,
                target_jid,
                name,
                description,
                date,
                location,
                join_link,
                is_canceled,
                expiration,
            ),
        )

    async def _send_event_internal(
        self,
        number: str,
        name: str,
        description: str | None = None,
        date: str | None = None,
        location: str | dict[str, Any] | None = None,
        join_link: str | None = None,
        is_canceled: bool | None = False,
        expiration: int | None = None,
    ) -> str:
        """Internal send event logic."""
        url = f"{self.host}/send_event"
        payload: dict[str, Any] = {
            "number": number,
            "name": name,
        }
        if description is not None:
            payload["description"] = description
        if date is not None:
            payload["date"] = date
        if location is not None:
            payload["location"] = location
        if join_link is not None:
            payload["joinLink"] = join_link
        if is_canceled is not None:
            payload["isCanceled"] = is_canceled
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Event: {name}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send event: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Event: {name}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_reaction(
        self,
        number: str,
        text: str,
        message_id: str,
    ) -> str:
        """Send a reaction to a specific message (with retry)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_reaction_internal, target_jid, text, message_id
            ),
        )

    async def _send_reaction_internal(
        self, number: str, text: str, message_id: str
    ) -> str:
        """Internal send reaction logic."""
        url = f"{self.host}/send_reaction"
        payload: dict[str, Any] = {
            "number": number,
            "reaction": text,
            "messageId": message_id,
        }
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Reaction: {text}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send reaction: {error_msg}")

            result = await resp.json()
            return str(result.get("id", ""))

        return ""

    async def set_webhook(
        self,
        url: str,
        enabled: bool = True,
        token: str | None = None,
    ) -> None:
        """Configure the webhook settings on the Addon."""
        api_url = f"{self.host}/settings/webhook"
        payload: dict[str, Any] = {"url": url, "enabled": enabled}
        if token:
            payload["token"] = token
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status != 200:
                text = await resp.text()
                error_msg = self._extract_error(text)
                raise HomeAssistantError(f"Failed to set webhook: {error_msg}")

    async def send_list(
        self,
        number: str,
        title: str,
        text: str,
        button_text: str,
        sections: list[dict[str, Any]],
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a list message (interactive menu)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_list_internal,
                target_jid,
                title,
                text,
                button_text,
                sections,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_list_internal(
        self,
        number: str,
        title: str,
        text: str,
        button_text: str,
        sections: list[dict[str, Any]],
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send list logic."""
        api_url = f"{self.host}/send_list"
        payload: dict[str, Any] = {
            "number": number,
            "title": title,
            "text": text,
            "button_text": button_text,
            "sections": sections,
        }
        if quoted_message_id:
            payload["quotedMessageId"] = quoted_message_id
        if expiration:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                resp_text = await resp.text()
                error_msg = self._extract_error(resp_text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"List: {title}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send list: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"List: {title}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_contact(
        self,
        number: str,
        contact_name: str,
        contact_number: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a contact card (VCard)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_contact_internal,
                target_jid,
                contact_name,
                contact_number,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_contact_internal(
        self,
        number: str,
        contact_name: str,
        contact_number: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send contact logic."""
        api_url = f"{self.host}/send_contact"
        payload: dict[str, Any] = {
            "number": number,
            "contactName": contact_name,
            "contactNumber": contact_number,
        }
        if quoted_message_id:
            payload["quotedMessageId"] = quoted_message_id
        if expiration:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                resp_text = await resp.text()
                error_msg = self._extract_error(resp_text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Contact: {contact_name}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send contact: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Contact: {contact_name}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def set_presence(self, number: str, presence: str) -> None:
        """Set presence (available, composing, recording, paused)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        url = f"{self.host}/set_presence"
        payload = {"number": target_jid, "presence": presence}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                raise HomeAssistantError(f"Failed to set presence: {error_msg}")

    async def send_buttons(
        self,
        number: str,
        text: str,
        buttons: list[dict[str, str]],
        footer: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a message with buttons (with retry)."""
        if not text:
            raise HomeAssistantError("Message text cannot be empty for send_buttons.")
        if not buttons:
            raise HomeAssistantError("Buttons list cannot be empty for send_buttons.")
        for i, b in enumerate(buttons):
            if (
                not isinstance(b, dict)
                or not (b.get("id") or b.get("buttonId"))
                or not (b.get("text") or b.get("displayText"))
            ):
                raise HomeAssistantError(
                    f"Invalid button at index {i}: each button must have an "
                    "'id' (or 'buttonId') and 'text' (or 'displayText')."
                )
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")

        if self.buttons_as_polls:
            seen_counts: dict[str, int] = {}
            poll_options: list[str] = []
            button_id_map: dict[str, str] = {}

            for i, b in enumerate(buttons):
                btn_id = str(b.get("id") or b.get("buttonId") or f"btn_{i}")
                raw_text = str(
                    b.get("text") or b.get("displayText") or f"Option {i + 1}"
                ).strip()
                if not raw_text:
                    raw_text = f"Option {i + 1}"

                if raw_text in seen_counts:
                    seen_counts[raw_text] += 1
                    unique_text = f"{raw_text} ({seen_counts[raw_text]})"
                else:
                    seen_counts[raw_text] = 1
                    unique_text = raw_text

                poll_options.append(unique_text)
                button_id_map[unique_text] = btn_id

            # WhatsApp requires at least 2 options for polls.
            # If only 1 button was provided, append a placeholder option
            # as an auto-fix for WhatsApp limitations.
            if len(poll_options) == 1:
                lang = getattr(self, "language", None) or "en"
                placeholder_label = (
                    "— (Platzhalter / WA-Limit) —"
                    if str(lang).lower().startswith("de")
                    else "— (Placeholder / WA Limit) —"
                )
                poll_options.append(placeholder_label)
                button_id_map[placeholder_label] = "__placeholder_ignore__"

            poll_question = f"{text}\n\n_{footer}_" if footer else text
            _LOGGER.debug(
                "Emulating buttons via WhatsApp Poll (buttons_as_polls=True): "
                "'%s' -> %s",
                poll_question,
                poll_options,
            )
            msg_id = await self.send_poll(
                number=target_jid,
                question=poll_question,
                options=poll_options,
                quoted_message_id=quoted_message_id,
                expiration=expiration,
                allow_multiple_responses=False,
            )
            if msg_id:
                self._active_button_polls[msg_id] = {
                    "question": poll_question,
                    "button_map": button_id_map,
                    "target": target_jid,
                }
                # Keep active_button_polls map bounded
                if len(self._active_button_polls) > 200:
                    oldest_key = next(iter(self._active_button_polls))
                    self._active_button_polls.pop(oldest_key, None)
            return msg_id

        _LOGGER.warning(
            "WhatsApp has deprecated interactive buttons on standard Multi-Device "
            "(Web) accounts. The message was dispatched, but mobile clients may only "
            "display plain text without buttons. For reliable 1-click interactions, "
            "enable the 'Emulate buttons using Polls' option in integration settings "
            "or use 'whatsapp.send_poll' directly."
        )
        return cast(
            str,
            await self._send_with_retry(
                self._send_buttons_internal,
                target_jid,
                text,
                buttons,
                footer,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_buttons_internal(
        self,
        number: str,
        text: str,
        buttons: list[dict[str, str]],
        footer: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send buttons logic."""
        url = f"{self.host}/send_buttons"
        formatted_buttons = [
            {
                "id": b.get("id") or b.get("buttonId") or f"btn_{i}",
                "buttonId": b.get("buttonId") or b.get("id") or f"btn_{i}",
                "text": b.get("text") or b.get("displayText") or "",
                "displayText": b.get("displayText") or b.get("text") or "",
            }
            for i, b in enumerate(buttons)
        ]
        payload: dict[str, Any] = {
            "number": number,
            "text": text,
            "message": text,
            "buttons": formatted_buttons,
            "footer": footer,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError(
                    "Invalid API Key. Please check your configuration."
                )
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Buttons: {text}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send buttons: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Buttons: {text}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def get_groups(self) -> list[dict[str, Any]]:
        """Fetch all participating groups."""
        url = f"{self.host}/groups"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params={"session_id": self.session_id},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 401:
                        raise HomeAssistantError("Invalid API Key")
                    if resp.status == 429:
                        data = await resp.json()
                        detail = data.get("detail", "Rate limited")
                        remaining = data.get("cooldown_remaining", "unknown")
                        raise HomeAssistantError(f"{detail} (Remaining: {remaining}s)")
                    if resp.status == 200:
                        data = await resp.json()
                        return list(data)
                    raise HomeAssistantError(f"Addon error {resp.status}")
            except HomeAssistantError:
                raise
            except Exception as e:
                _LOGGER.error("Error fetching groups from addon: %s", e)
                return []

    async def mark_as_read(self, number: str, message_id: str | None = None) -> None:
        """Mark a message (or all messages) as read.

        Args:
            number: Target phone number or group ID
            message_id: Optional specific message ID.
                If None, marks all unread messages.
        """
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        url = f"{self.host}/mark_as_read"
        payload: dict[str, Any] = {"number": target_jid}
        if message_id:
            payload["messageId"] = message_id
        # If no messageId, addon will mark all unread messages
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key. Please verify in settings.")
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                raise HomeAssistantError(f"Failed to mark message as read: {error_msg}")

    async def get_contacts(self) -> list[dict[str, Any]]:
        """Fetch all contacts from the paired phone stored in the addon cache."""
        url = f"{self.host}/contacts"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params={"session_id": self.session_id},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 401:
                        raise HomeAssistantError("Invalid API Key")
                    if resp.status == 200:
                        data = await resp.json()
                        return list(data)
                    raise HomeAssistantError(f"Addon error {resp.status}")
            except HomeAssistantError:
                raise
            except Exception as e:
                _LOGGER.error("Error fetching contacts from addon: %s", e)
                return []

    async def check_number(self, number: str) -> dict[str, Any]:
        """Check if phone number exists on WhatsApp & paired phone contacts."""
        url = f"{self.host}/contacts/check"
        payload = {"number": number}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                result: dict[str, Any] = await resp.json()
                return result
            text_content = await resp.text()
            error_msg = self._extract_error(text_content)
            raise HomeAssistantError(f"Failed to check number: {error_msg}")

    async def create_group(
        self, subject: str, participants: list[str]
    ) -> dict[str, Any]:
        """Create a new WhatsApp group."""
        url = f"{self.host}/groups/create"
        payload = {"subject": subject, "participants": participants}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 404:
                raise HomeAssistantError("Failed to create group: endpoint not found")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to create group: {self._extract_error(text)}"
            )

    async def get_group_info(self, group_jid: str) -> dict[str, Any]:
        """Get group metadata and participant details."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/info"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 404:
                raise HomeAssistantError(f"Target chat {jid} does not exist.")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to get group info: {self._extract_error(text)}"
            )

    async def add_group_participants(
        self, group_jid: str, participants: list[str]
    ) -> dict[str, Any]:
        """Add participants to a group."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/participants/add"
        payload = {"number": jid, "participants": participants}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to add group participants: {self._extract_error(text)}"
            )

    async def remove_group_participants(
        self, group_jid: str, participants: list[str]
    ) -> dict[str, Any]:
        """Remove participants from a group."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/participants/remove"
        payload = {"number": jid, "participants": participants}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to remove group participants: {self._extract_error(text)}"
            )

    async def promote_group_participants(
        self, group_jid: str, participants: list[str]
    ) -> dict[str, Any]:
        """Promote group participants to admin."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/participants/promote"
        payload = {"number": jid, "participants": participants}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to promote participants: {self._extract_error(text)}"
            )

    async def demote_group_participants(
        self, group_jid: str, participants: list[str]
    ) -> dict[str, Any]:
        """Demote group admins to regular participants."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/participants/demote"
        payload = {"number": jid, "participants": participants}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to demote participants: {self._extract_error(text)}"
            )

    async def leave_group(self, group_jid: str) -> dict[str, Any]:
        """Leave a group."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/leave"
        payload = {"number": jid}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to leave group: {self._extract_error(text)}"
            )

    async def update_group_subject(
        self, group_jid: str, subject: str
    ) -> dict[str, Any]:
        """Update group subject/title."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/subject"
        payload = {"number": jid, "subject": subject}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update group subject: {self._extract_error(text)}"
            )

    async def update_group_description(
        self, group_jid: str, description: str
    ) -> dict[str, Any]:
        """Update group description."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/description"
        payload = {"number": jid, "description": description}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update group description: {self._extract_error(text)}"
            )

    async def update_group_settings(
        self,
        group_jid: str,
        announce: bool | None = None,
        locked: bool | None = None,
    ) -> dict[str, Any]:
        """Update group settings (announcement mode, locked info)."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/settings"
        payload: dict[str, Any] = {"number": jid}
        if announce is not None:
            payload["announce"] = announce
        if locked is not None:
            payload["locked"] = locked

        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update group settings: {self._extract_error(text)}"
            )

    async def get_group_invite_code(self, group_jid: str) -> dict[str, Any]:
        """Fetch group invite code and link."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/invite_code"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to get invite code: {self._extract_error(text)}"
            )

    async def revoke_group_invite_code(self, group_jid: str) -> dict[str, Any]:
        """Revoke existing group invite code and issue a new one."""
        jid = self.ensure_jid(group_jid)
        url = f"{self.host}/groups/revoke_invite"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to revoke invite code: {self._extract_error(text)}"
            )

    async def join_group_via_invite(self, code: str) -> dict[str, Any]:
        """Join a group using an invite code/link."""
        url = f"{self.host}/groups/join"
        payload = {"code": code}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to join group via invite: {self._extract_error(text)}"
            )

    async def get_profile_picture(self, target: str) -> str | None:
        """Fetch profile picture URL for a contact or group."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/contacts/profile_picture"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                data = await resp.json()
                return cast(str | None, data.get("profile_picture_url"))
            return None

    async def get_contact_about(self, target: str) -> dict[str, Any]:
        """Fetch status/about message of a contact."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/contacts/about"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to get contact status/about: {self._extract_error(text)}"
            )

    async def block_contact(self, target: str) -> dict[str, Any]:
        """Block a contact."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/contacts/block"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to block contact: {self._extract_error(text)}"
            )

    async def unblock_contact(self, target: str) -> dict[str, Any]:
        """Unblock a contact."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/contacts/unblock"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unblock contact: {self._extract_error(text)}"
            )

    async def star_message(
        self, target: str, message_id: str, star: bool = True
    ) -> dict[str, Any]:
        """Star or unstar a specific message."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/star_message" if star else f"{self.host}/unstar_message"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "messageId": message_id, "star": star},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to star/unstar message: {self._extract_error(text)}"
            )

    async def unstar_message(self, target: str, message_id: str) -> dict[str, Any]:
        """Unstar a specific message."""
        return await self.star_message(target, message_id, star=False)

    async def pin_message(
        self, target: str, message_id: str, duration: int = 86400
    ) -> dict[str, Any]:
        """Pin a message in a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/pin_message"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "messageId": message_id, "duration": duration},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to pin message: {self._extract_error(text)}"
            )

    async def unpin_message(self, target: str, message_id: str) -> dict[str, Any]:
        """Unpin a message in a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/unpin_message"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "messageId": message_id},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unpin message: {self._extract_error(text)}"
            )

    async def forward_message(
        self, source_target: str, message_id: str, destination_target: str
    ) -> dict[str, Any]:
        """Forward an existing message to another chat."""
        src_jid = self.ensure_jid(source_target)
        dst_jid = self.ensure_jid(destination_target)
        url = f"{self.host}/forward_message"
        payload = {
            "number": src_jid,
            "messageId": message_id,
            "targetNumber": dst_jid,
        }
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to forward message: {self._extract_error(text)}"
            )

    async def send_status(
        self,
        message: str | None = None,
        url: str | None = None,
        caption: str | None = None,
    ) -> dict[str, Any]:
        """Post a text or media status/story to WhatsApp."""
        api_url = f"{self.host}/send_status"
        payload: dict[str, Any] = {}
        if message:
            payload["message"] = message
        if url:
            payload["url"] = self._normalize_url(url)
        if caption:
            payload["caption"] = caption

        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to post status: {self._extract_error(text)}"
            )

    async def archive_chat(self, target: str) -> dict[str, Any]:
        """Archive a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/archive"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to archive chat: {self._extract_error(text)}"
            )

    async def unarchive_chat(self, target: str) -> dict[str, Any]:
        """Unarchive a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/unarchive"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unarchive chat: {self._extract_error(text)}"
            )

    async def mute_chat(
        self, target: str, duration_ms: int = 8 * 3600 * 1000
    ) -> dict[str, Any]:
        """Mute a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/mute"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "durationMs": duration_ms},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to mute chat: {self._extract_error(text)}"
            )

    async def unmute_chat(self, target: str) -> dict[str, Any]:
        """Unmute a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/unmute"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unmute chat: {self._extract_error(text)}"
            )

    async def get_channel_info(self, target_or_code: str) -> dict[str, Any]:
        """Fetch metadata for a WhatsApp Channel (Newsletter)."""
        url = f"{self.host}/channels/info"
        payload = (
            {"code": target_or_code}
            if not target_or_code.endswith("@newsletter")
            and not target_or_code.isdigit()
            else {"number": self.ensure_jid(target_or_code)}
        )
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to get channel info: {self._extract_error(text)}"
            )

    async def follow_channel(self, target: str) -> dict[str, Any]:
        """Follow a WhatsApp Channel (Newsletter)."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/channels/follow"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to follow channel: {self._extract_error(text)}"
            )

    async def unfollow_channel(self, target: str) -> dict[str, Any]:
        """Unfollow a WhatsApp Channel (Newsletter)."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/channels/unfollow"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unfollow channel: {self._extract_error(text)}"
            )

    async def mute_channel(self, target: str) -> dict[str, Any]:
        """Mute a WhatsApp Channel (Newsletter)."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/channels/mute"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to mute channel: {self._extract_error(text)}"
            )

    async def unmute_channel(self, target: str) -> dict[str, Any]:
        """Unmute a WhatsApp Channel (Newsletter)."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/channels/unmute"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to unmute channel: {self._extract_error(text)}"
            )

    async def add_chat_label(self, target: str, label_id: str) -> dict[str, Any]:
        """Add a Business label to a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/labels/add_to_chat"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "labelId": label_id},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to add label: {self._extract_error(text)}"
            )

    async def remove_chat_label(self, target: str, label_id: str) -> dict[str, Any]:
        """Remove a Business label from a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/labels/remove_from_chat"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid, "labelId": label_id},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to remove label: {self._extract_error(text)}"
            )

    async def mark_as_unread(self, target: str) -> dict[str, Any]:
        """Mark a chat as unread."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/mark_as_unread"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to mark chat as unread: {self._extract_error(text)}"
            )

    async def clear_chat(self, target: str) -> dict[str, Any]:
        """Clear all messages in a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/clear"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 404:
                raise HomeAssistantError(f"Target chat {target} does not exist.")
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to clear chat: {self._extract_error(text)}"
            )

    async def delete_chat(self, target: str) -> dict[str, Any]:
        """Delete a chat."""
        jid = self.ensure_jid(target)
        url = f"{self.host}/chats/delete"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json={"number": jid},
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 404:
                raise HomeAssistantError(f"Target chat {target} does not exist.")
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to delete chat: {self._extract_error(text)}"
            )

    async def get_chat_messages(self, target: str, limit: int = 50) -> dict[str, Any]:
        """Fetch stored messages for a chat."""
        jid = self.ensure_jid(target) or target
        url = f"{self.host}/chats/messages"

        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        params: dict[str, str] = {"number": jid, "limit": str(limit)}

        if self.session_id:
            params["session_id"] = self.session_id
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to fetch chat messages: {self._extract_error(text)}"
            )

    async def get_moderation_config(self) -> dict[str, Any]:
        """Fetch moderation configuration from addon."""
        url = f"{self.host}/api/moderation/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to fetch moderation config: {self._extract_error(text)}"
            )

    async def update_moderation_config(
        self,
        global_enabled: bool | None = None,
        group_id: str | None = None,
        group_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Update global or group moderation configuration."""
        url = f"{self.host}/api/moderation/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        payload: dict[str, Any] = {}
        if global_enabled is not None:
            payload["global_enabled"] = global_enabled
        if group_id and group_config:
            payload["group_id"] = group_id
            payload["group_config"] = group_config
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update moderation config: {self._extract_error(text)}"
            )

    async def enable_group_moderation(self, group_id: str) -> dict[str, Any]:
        """Enable moderation for a specific group."""
        url = f"{self.host}/api/moderation/groups/{group_id}/enable"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to enable group moderation: {self._extract_error(text)}"
            )

    async def disable_group_moderation(self, group_id: str) -> dict[str, Any]:
        """Disable moderation for a specific group."""
        url = f"{self.host}/api/moderation/groups/{group_id}/disable"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to disable group moderation: {self._extract_error(text)}"
            )

    async def warn_user(
        self, group_id: str, user_id: str, reason: str | None = None
    ) -> dict[str, Any]:
        """Issue a warning to a group member."""
        url = f"{self.host}/api/moderation/groups/{group_id}/warn"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        payload = {"user_id": user_id, "reason": reason or "Admin warning"}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to warn user: {self._extract_error(text)}"
            )

    async def clear_warnings(self, group_id: str, user_id: str) -> dict[str, Any]:
        """Clear active warnings for a group member."""
        url = f"{self.host}/api/moderation/groups/{group_id}/warn/{user_id}"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.delete(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to clear warnings: {self._extract_error(text)}"
            )

    async def export_moderation_config(self, group_id: str) -> dict[str, Any]:
        """Export moderation config for a group."""
        url = f"{self.host}/api/moderation/groups/{group_id}/export"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to export moderation config: {self._extract_error(text)}"
            )

    async def import_moderation_config(
        self, group_id: str, config_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Import moderation config into a group."""
        url = f"{self.host}/api/moderation/groups/{group_id}/import"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=config_data,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to import moderation config: {self._extract_error(text)}"
            )

    async def run_diagnostic(self) -> dict[str, Any]:
        """Trigger backend diagnostic run on the addon."""
        url = f"{self.host}/api/diagnostics/run"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to run diagnostic: {self._extract_error(text)}"
            )

    async def get_telegram_config(self) -> dict[str, Any]:
        """Fetch Telegram bridge configuration from addon."""
        url = f"{self.host}/api/telegram/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to fetch Telegram config: {self._extract_error(text)}"
            )

    async def update_telegram_config(
        self, bot_token: str | None = None, enabled: bool | None = None
    ) -> dict[str, Any]:
        """Update Telegram bot token or bridge state."""
        url = f"{self.host}/api/telegram/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        payload: dict[str, Any] = {}
        if bot_token is not None:
            payload["bot_token"] = bot_token
        if enabled is not None:
            payload["enabled"] = enabled
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                json=payload,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update Telegram config: {self._extract_error(text)}"
            )

    async def add_telegram_mapping(
        self,
        wa_jid: str,
        tg_chat_id: str,
        bot_id: str | None = None,
        mapping_name: str | None = None,
        wa_name: str | None = None,
        tg_chat_title: str | None = None,
        sync_mode: str = "bidirectional",
        include_group_name: bool = False,
        include_sender_name: bool = True,
        sync_self_messages: bool = False,
        tg_thread_id: str | None = None,
        convert_formatting: bool = True,
        anonymize_phone_numbers: bool = False,
        ignore_command_prefixes: str = "",
        sync_reactions: bool = True,
        sync_edits: bool = True,
        sync_deletions: bool = True,
        is_direct_chat_mirror: bool = False,
    ) -> dict[str, Any]:
        """Create or update a Telegram to WhatsApp chat mapping."""
        url = f"{self.host}/api/telegram/mappings"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        payload = {
            "bot_id": bot_id,
            "mapping_name": mapping_name,
            "wa_jid": wa_jid,
            "tg_chat_id": tg_chat_id,
            "wa_name": wa_name,
            "tg_chat_title": tg_chat_title,
            "sync_mode": sync_mode,
            "include_group_name": include_group_name,
            "include_sender_name": include_sender_name,
            "sync_self_messages": sync_self_messages,
            "tg_thread_id": tg_thread_id,
            "convert_formatting": convert_formatting,
            "anonymize_phone_numbers": anonymize_phone_numbers,
            "ignore_command_prefixes": ignore_command_prefixes,
            "sync_reactions": sync_reactions,
            "sync_edits": sync_edits,
            "sync_deletions": sync_deletions,
            "is_direct_chat_mirror": is_direct_chat_mirror,
        }
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                json=payload,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to add Telegram mapping: {self._extract_error(text)}"
            )

    async def delete_telegram_mapping(self, mapping_id: str) -> dict[str, Any]:
        """Delete a Telegram chat mapping."""
        url = f"{self.host}/api/telegram/mappings/{mapping_id}"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.delete(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to delete Telegram mapping: {self._extract_error(text)}"
            )

    async def set_global_moderation_enabled(self, enabled: bool) -> dict[str, Any]:
        """Enable or disable global moderation engine."""
        url = f"{self.host}/api/moderation/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                json={"global_enabled": enabled},
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            err_msg = self._extract_error(text)
            raise HomeAssistantError(
                f"Failed to update global moderation config: {err_msg}"
            )

    async def prepare_update(self) -> dict[str, Any]:
        """Signal to the addon that an update is about to begin."""
        url = f"{self.host}/api/system/prepare_update"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.post(
                    url,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp,
            ):
                if resp.status == 200:
                    return cast(dict[str, Any], await resp.json())
        except Exception:  # noqa: BLE001
            pass
        return {}

    async def set_telegram_bridge_enabled(self, enabled: bool) -> dict[str, Any]:
        """Enable or disable global Telegram bridge."""
        url = f"{self.host}/api/telegram/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                json={"enabled": enabled},
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to toggle Telegram bridge: {self._extract_error(text)}"
            )

    async def get_auto_responder_config(self) -> dict[str, Any]:
        """Fetch auto responder configuration from addon."""
        url = f"{self.host}/api/autoresponder/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.get(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to fetch auto responder config: {self._extract_error(text)}"
            )

    async def set_auto_responder_config(
        self,
        enabled: bool | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        direct_only: bool | None = None,
        once_per_contact: bool | None = None,
        message_template: str | None = None,
    ) -> dict[str, Any]:
        """Update auto responder configuration."""
        url = f"{self.host}/api/autoresponder/config"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        payload: dict[str, Any] = {}
        if enabled is not None:
            payload["enabled"] = enabled
        if start_time is not None:
            payload["start_time"] = start_time
        if end_time is not None:
            payload["end_time"] = end_time
        if direct_only is not None:
            payload["direct_only"] = direct_only
        if once_per_contact is not None:
            payload["once_per_contact"] = once_per_contact
        if message_template is not None:
            payload["message_template"] = message_template

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            raise HomeAssistantError(
                f"Failed to update auto responder config: {self._extract_error(text)}"
            )

    async def set_auto_responder_enabled(self, enabled: bool) -> dict[str, Any]:
        """Enable or disable Auto Responder."""
        return await self.set_auto_responder_config(enabled=enabled)

    async def reset_auto_responder_seen(self) -> dict[str, Any]:
        """Reset seen recipients for Auto Responder."""
        url = f"{self.host}/api/autoresponder/reset-seen"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp,
        ):
            if resp.status == 200:
                return cast(dict[str, Any], await resp.json())
            text = await resp.text()
            err_msg = self._extract_error(text)
            raise HomeAssistantError(
                f"Failed to reset auto responder seen contacts: {err_msg}"
            )
