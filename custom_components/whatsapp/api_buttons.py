# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


class ApiButtonsMixin:
    """Methods `mark_as_read` .. `get_group_invite_code` for WhatsAppApiClient."""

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
