# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


class ApiGroupAdminMixin:
    """Methods `get_channel_info` .. `warn_user` for WhatsAppApiClient."""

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
