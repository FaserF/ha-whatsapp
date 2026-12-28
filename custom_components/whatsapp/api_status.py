# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc,has-type"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .api_errors import WhatsAppAuthError
from .helpers import is_connection_or_dns_error

_LOGGER = logging.getLogger(__name__)


class ApiStatusMixin:
    """Methods `get_passkey_status` .. `send_image` for WhatsAppApiClient."""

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
                    target_label = "<none>"
                    if args:
                        raw_target = str(args[0])
                        target_label = next(
                            (
                                f"*{sfx}"
                                for sfx in (
                                    "@s.whatsapp.net",
                                    "@g.us",
                                    "@lid",
                                    "@newsletter",
                                )
                                if raw_target.endswith(sfx)
                            ),
                            "<redacted>",
                        )
                    _LOGGER.error(
                        "WhatsApp server rejected message stanza (479 "
                        "smax-invalid) for target %s: %s. This indicates "
                        "malformed addressing (e.g. device-qualified or "
                        "LID/PN-mismatched JID) or a stale linked-device "
                        "session in the addon; not retrying identical "
                        "payload. Relink the device / update the addon "
                        "if this persists.",
                        target_label,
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

        if last_error is not None:
            raise RuntimeError(str(last_error)) from last_error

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
