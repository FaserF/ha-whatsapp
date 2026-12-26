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


def register_core_services(
    hass: HomeAssistant,
    _handle_service: Any,
    _handle_search_groups: Any,
) -> tuple[Any, Any, dict[Any, Any], dict[Any, Any]]:
    """Register core messaging, media, poll, and group search services."""

    def _validate_service_targets(val: Any) -> list[str] | str:
        if isinstance(val, (list, tuple, set)):
            cleaned = [cv.string(x) for x in val]
            if not cleaned:
                raise vol.Invalid("Target recipient list cannot be empty")
            return cleaned
        s = cv.string(val).strip()
        if not s:
            raise vol.Invalid("Target recipient cannot be empty")
        return str(s)

    s_target_field = vol.All(vol.Any(cv.string, [cv.string]), _validate_service_targets)
    s_account: dict[vol.Marker, Any] = {vol.Optional("account"): cv.string}  # type: ignore[misc]
    # Note: Both 'quote' and 'reply_to' are accepted for backwards compatibility.
    # If both are provided, 'quote' takes precedence over 'reply_to'.
    s_quotable: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_account,
        vol.Optional("quote"): cv.string,
        vol.Optional("reply_to"): cv.string,
        vol.Optional("expiration"): vol.Any(None, vol.Coerce(int)),
    }

    msg_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("message"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_message",
        _handle_service,
        schema=vol.Schema(msg_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )

    def _validate_poll_options(value: Any) -> list[str]:
        raw_list = cv.ensure_list(value)
        cleaned = [str(opt).strip() for opt in raw_list if str(opt).strip()]
        if len(cleaned) < 2:
            raise vol.Invalid(
                "WhatsApp polls require at least 2 voting options (maximum 12)."
            )
        if len(cleaned) > 12:
            raise vol.Invalid("WhatsApp polls support a maximum of 12 options.")
        if len(set(cleaned)) != len(cleaned):
            raise vol.Invalid(
                "WhatsApp polls require unique voting options. "
                "Duplicate options are not allowed."
            )
        return cleaned

    poll_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("question"): cv.string,
        vol.Required("options"): _validate_poll_options,
        vol.Optional("allow_multiple_responses", default=False): cv.boolean,
    }
    hass.services.async_register(
        DOMAIN,
        "send_poll",
        _handle_service,
        schema=vol.Schema(poll_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    image_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("url"): cv.string,
        vol.Optional("caption"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_image",
        _handle_service,
        schema=vol.Schema(image_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    doc_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("url"): cv.string,
        vol.Optional("file_name"): cv.string,
        vol.Optional("message"): cv.string,
        vol.Optional("mimetype"): cv.string,
        vol.Optional("mime_type"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_document",
        _handle_service,
        schema=vol.Schema(doc_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    video_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("url"): cv.string,
        vol.Optional("message"): cv.string,
        vol.Optional("seconds"): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "send_video",
        _handle_service,
        schema=vol.Schema(video_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    audio_schema: dict[vol.Marker, Any] = {  # type: ignore[misc]
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("url"): cv.string,
        vol.Optional("ptt", default=False): cv.boolean,
        vol.Optional("seconds"): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "send_audio",
        _handle_service,
        schema=vol.Schema(audio_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    revoke_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("message_id"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "revoke_message",
        _handle_service,
        schema=vol.Schema(revoke_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    edit_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("message_id"): cv.string,
        vol.Required("message"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "edit_message",
        _handle_service,
        schema=vol.Schema(edit_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    list_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): s_target_field,
        vol.Required("sections"): cv.match_all,
        vol.Optional("expiration"): vol.Any(None, vol.Coerce(int)),
        vol.Optional("title"): cv.string,
        vol.Optional("text"): cv.string,
        vol.Optional("button_text"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_list",
        _handle_service,
        schema=vol.Schema(list_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    contact_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): s_target_field,
        vol.Required("name"): cv.string,
        vol.Required("contact_number"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_contact",
        _handle_service,
        schema=vol.Schema(contact_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    webhook_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("url"): cv.string,
        vol.Optional("enabled", default=True): cv.boolean,
        vol.Optional("token"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "configure_webhook",
        _handle_service,
        schema=vol.Schema(webhook_schema),
    )
    loc_schema: dict[vol.Marker, Any] = {
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("latitude"): vol.Coerce(float),
        vol.Required("longitude"): vol.Coerce(float),
        vol.Optional("name"): cv.string,
        vol.Optional("address"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_location",
        _handle_service,
        schema=vol.Schema(loc_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    event_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): s_target_field,
        vol.Required("name"): cv.string,
        vol.Optional("description"): cv.string,
        vol.Optional("date"): cv.string,
        vol.Optional("location"): vol.Any(cv.string, dict),
        vol.Optional("join_link"): cv.string,
        vol.Optional("is_canceled"): cv.boolean,
        vol.Optional("expiration"): cv.positive_int,
    }
    hass.services.async_register(
        DOMAIN,
        "send_event",
        _handle_service,
        schema=vol.Schema(event_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    react_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): s_target_field,
        vol.Required("reaction"): cv.string,
        vol.Required("message_id"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_reaction",
        _handle_service,
        schema=vol.Schema(react_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    presence_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("presence"): vol.In(
            ["available", "unavailable", "composing", "recording", "paused"]
        ),
    }
    hass.services.async_register(
        DOMAIN,
        "update_presence",
        _handle_service,
        schema=vol.Schema(presence_schema),
    )
    buttons_schema: dict[vol.Marker, Any] = {
        **s_quotable,
        vol.Required("target"): s_target_field,
        vol.Required("message"): cv.string,
        vol.Required("buttons"): vol.All(cv.ensure_list, [dict]),
        vol.Optional("footer"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "send_buttons",
        _handle_service,
        schema=vol.Schema(buttons_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    search_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Optional("name_filter", default=""): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "search_groups",
        _handle_service,
        schema=vol.Schema(search_schema),
    )
    mark_as_read_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Optional("message_id"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "mark_as_read",
        _handle_service,
        schema=vol.Schema(mark_as_read_schema),
    )
    get_contacts_schema: dict[vol.Marker, Any] = {
        **s_account,
    }
    hass.services.async_register(
        DOMAIN,
        "get_contacts",
        _handle_service,
        schema=vol.Schema(get_contacts_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )
    check_number_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("number"): cv.string,
    }
    hass.services.async_register(
        DOMAIN,
        "check_number",
        _handle_service,
        schema=vol.Schema(check_number_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )

    create_group_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("subject"): cv.string,
        vol.Required("participants"): vol.All(cv.ensure_list, [cv.string]),
    }
    hass.services.async_register(
        DOMAIN,
        "create_group",
        _handle_service,
        schema=vol.Schema(create_group_schema),
        supports_response=SupportsResponse.OPTIONAL,
    )

    group_participants_schema: dict[vol.Marker, Any] = {
        **s_account,
        vol.Required("target"): cv.string,
        vol.Required("participants"): vol.All(cv.ensure_list, [cv.string]),
    }

    return (
        _validate_service_targets,
        _validate_poll_options,
        s_account,
        group_participants_schema,
    )
