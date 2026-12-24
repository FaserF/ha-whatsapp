# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .api_errors import WhatsAppAuthError
from .api_interactive import (
    _format_list_fallback_text,
    _is_interactive_unsupported_error,
)

_LOGGER = logging.getLogger(__name__)


class ApiMediaMixin:
    """Methods `_edit_message_internal` .. `send_list` for WhatsAppApiClient."""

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
        try:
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
        except HomeAssistantError as err:
            if not _is_interactive_unsupported_error(err):
                raise
            _LOGGER.warning(
                "Interactive list unsupported by gateway (%s); falling back to plain text.",
                err,
            )
            fallback_text = _format_list_fallback_text(
                title, text, button_text, sections
            )
            return cast(
                str,
                await self.send_message(
                    target_jid,
                    fallback_text,
                    quoted_message_id=quoted_message_id,
                    expiration=expiration,
                ),
            )
