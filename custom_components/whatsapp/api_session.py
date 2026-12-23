# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .api_errors import WhatsAppAuthError, WhatsAppRateLimitError
from .const import DOMAIN
from .helpers import is_connection_or_dns_error
from .helpers import safe_text as _safe_text

_LOGGER = logging.getLogger(__name__)


class ApiSessionMixin:
    """Methods `start_session` .. `get_dashboard` for WhatsAppApiClient."""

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
