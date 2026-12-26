# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


class ApiChatsMixin:
    """Methods `clear_warnings` .. `reset_auto_responder_seen` for WhatsAppApiClient."""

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
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("prepare_update notification failed: %s", err)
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
