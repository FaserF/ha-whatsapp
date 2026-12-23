"""Search groups service handler for HA WhatsApp."""

from __future__ import annotations

from logging import getLogger
from typing import Any

from homeassistant.core import HomeAssistant

from .api import WhatsAppApiClient

_LOGGER = getLogger(__name__)


def make_search_groups_handler(hass: HomeAssistant, get_client_cb: Any) -> Any:
    """Build and return the whatsapp.search_groups service handler."""

    async def _handle_search_groups(
        hass: HomeAssistant, client: WhatsAppApiClient, name_filter: str
    ) -> None:
        """Handle search_groups separately to keep generic router cleaner."""
        name_filter = name_filter.lower()
        try:
            groups = await client.get_groups()

            def group_name(group: dict[str, Any]) -> str:
                return str(group.get("name") or group.get("subject") or "Unnamed group")

            def participant_count(group: dict[str, Any]) -> str:
                return str(
                    group.get("participants")
                    or group.get("participantsCount")
                    or group.get("participantCount")
                    or 0
                )

            if name_filter:
                groups = [g for g in groups if name_filter in group_name(g).lower()]

            if not groups:
                msg_suffix = f' matching "{name_filter}"' if name_filter else ""
                message = f"No groups found{msg_suffix}."
            else:
                table = "| Name | Group ID | Participants |\n| :--- | :--- | :--- |\n"
                for g in groups:
                    table += (
                        f"| {group_name(g)} | `{g.get('id', 'unknown')}` | "
                        f"{participant_count(g)} |\n"
                    )

                message = (
                    f"Found {len(groups)} group(s):\n\n{table}\n\n"
                    "*Tip: Use the Group ID in the 'target' field of other services.*"
                )

            await hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "title": "WhatsApp Group Search",
                    "message": message,
                    "notification_id": "whatsapp_group_search",
                },
            )
        except Exception as e:  # Changed from bare except
            _LOGGER.error("Failed to search groups", exc_info=e)
            error_str = str(e)
            error_details = error_str[:200]
            await hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "title": "WhatsApp Group Search Error",
                    "message": (
                        f"An error occurred while searching groups: {error_details}"
                    ),
                    "notification_id": "whatsapp_group_search_error",
                },
            )

    return _handle_search_groups
