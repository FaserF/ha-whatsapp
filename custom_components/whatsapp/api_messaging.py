# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .api_errors import WhatsAppAuthError

_LOGGER = logging.getLogger(__name__)


class ApiMessagingMixin:
    """Methods `_send_image_internal` .. `edit_message` for WhatsAppApiClient."""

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
