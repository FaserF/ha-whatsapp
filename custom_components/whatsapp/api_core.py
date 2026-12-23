# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc,has-type"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import AsyncGenerator
from typing import Any

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .api_errors import WhatsAppAuthError, WhatsAppRateLimitError
from .helpers import normalize_media_url

_LOGGER = logging.getLogger(__name__)


class ApiCoreMixin:
    """Methods `_extract_error` .. `_poll_loop` for WhatsAppApiClient."""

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
            getattr(self, "_watchdog_timeout", max(180.0, interval * 10.0))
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
            log_fn = _LOGGER.warning if is_stalled else _LOGGER.debug
            log_fn(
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
