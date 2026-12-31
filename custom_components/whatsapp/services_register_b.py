"""Service schema definitions and registration for HA WhatsApp."""

from __future__ import annotations

from typing import Any

import homeassistant.helpers.config_validation as cv

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.core import HomeAssistant, SupportsResponse

from .const import DOMAIN


def register_extended_services(
    hass: HomeAssistant,
    _handle_service: Any,
    _validate_service_targets: Any,
    _validate_poll_options: Any,
    s_account: dict[Any, Any],
    group_participants_schema: dict[Any, Any],
) -> None:
    """Register group, chat, contact, channel, moderation, and bridge services."""

    hass.services.async_register(
        DOMAIN,
        "add_group_participant",
        _handle_service,
        schema=vol.Schema(group_participants_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "remove_group_participant",
        _handle_service,
        schema=vol.Schema(group_participants_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "promote_group_participant",
        _handle_service,
        schema=vol.Schema(group_participants_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "demote_group_participant",
        _handle_service,
        schema=vol.Schema(group_participants_schema),
    )

    target_only_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "leave_group",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )

    group_subject_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("subject"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "update_group_subject",
        _handle_service,
        schema=vol.Schema(group_subject_schema),
    )

    group_desc_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("description"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "update_group_description",
        _handle_service,
        schema=vol.Schema(group_desc_schema),
    )

    group_settings_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Optional("announce"): cv.boolean,
        vol.Optional("locked"): cv.boolean,
    }
    hass.services.async_register(
        DOMAIN,
        "update_group_settings",
        _handle_service,
        schema=vol.Schema(group_settings_schema),
    )

    join_group_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("code"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "join_group",
        _handle_service,
        schema=vol.Schema(join_group_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )

    msg_id_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("message_id"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "star_message",
        _handle_service,
        schema=vol.Schema(msg_id_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unstar_message",
        _handle_service,
        schema=vol.Schema(msg_id_schema),
    )

    pin_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("message_id"): cv.string,
        vol.Optional("duration", default=86400): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "pin_message",
        _handle_service,
        schema=vol.Schema(pin_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unpin_message",
        _handle_service,
        schema=vol.Schema(msg_id_schema),
    )

    forward_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("message_id"): cv.string,
        vol.Required("destination"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "forward_message",
        _handle_service,
        schema=vol.Schema(forward_schema),
    )

    status_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Optional("message"): cv.string,
        vol.Optional("url"): cv.string,
        vol.Optional("caption"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_status",
        _handle_service,
        schema=vol.Schema(status_schema),
    )

    hass.services.async_register(
        DOMAIN,
        "get_profile_picture",
        _handle_service,
        schema=vol.Schema(target_only_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        "get_contact_info",
        _handle_service,
        schema=vol.Schema(target_only_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        "block_contact",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unblock_contact",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "archive_chat",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unarchive_chat",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )

    mute_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Optional("duration_ms", default=8 * 3600 * 1000): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "mute_chat",
        _handle_service,
        schema=vol.Schema(mute_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unmute_chat",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )

    channel_info_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Optional("target"): cv.string,
        vol.Optional("code"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "get_channel_info",
        _handle_service,
        schema=vol.Schema(channel_info_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        "follow_channel",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unfollow_channel",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "mute_channel",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "unmute_channel",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )

    chat_label_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("label_id"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "add_chat_label",
        _handle_service,
        schema=vol.Schema(chat_label_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "remove_chat_label",
        _handle_service,
        schema=vol.Schema(chat_label_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "mark_as_unread",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "clear_chat",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "delete_chat",
        _handle_service,
        schema=vol.Schema(target_only_schema),
    )

    get_messages_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Optional("limit", default=50): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "get_chat_messages",
        _handle_service,
        schema=vol.Schema(get_messages_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )

    auto_responder_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Optional("enabled"): cv.boolean,
        vol.Optional("start_time"): vol.Any(cv.string, None),
        vol.Optional("end_time"): vol.Any(cv.string, None),
        vol.Optional("direct_only"): cv.boolean,
        vol.Optional("once_per_contact"): cv.boolean,
        vol.Optional("message_template"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "set_auto_responder",
        _handle_service,
        schema=vol.Schema(auto_responder_schema),
    )
    hass.services.async_register(
        DOMAIN,
        "reset_auto_responder_seen",
        _handle_service,
        schema=vol.Schema(s_account),
    )

    get_participants_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("group_jid"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "get_group_participants",
        _handle_service,
        schema=vol.Schema(get_participants_schema),
        supports_response=SupportsResponse.ONLY,
    )
