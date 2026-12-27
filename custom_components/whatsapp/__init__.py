"""HA WhatsApp integration entry point.

This module is the heart of the Home Assistant WhatsApp integration. It
is responsible for:

1. **Setup** (:func:`async_setup_entry`) – Reads the config entry, creates
   a :class:`~.api.WhatsAppApiClient`, starts the WebSocket/polling loop,
   registers HA services (``send_message``, ``send_image``, …), and spins
   up the :class:`~.coordinator.WhatsAppDataUpdateCoordinator`.
2. **Tear-down** (:func:`async_unload_entry`) – Cancels all background
   tasks, closes the HTTP session, and unloads all platform entities.
3. **Incoming-message handling** – Fires
   :attr:`~.const.EVENT_MESSAGE_RECEIVED` Home Assistant events for every
   message received from the addon, optionally marks them as read, and
   applies whitelist filtering.
4. **Service registration** – Binds ``whatsapp.send_message``,
   ``whatsapp.send_image``, ``whatsapp.send_document``, … services to
   the :class:`~.api.WhatsAppApiClient` methods so that automations can
   call them directly.
"""

from __future__ import annotations

from logging import getLogger
from typing import Any

import homeassistant.helpers.config_validation as cv
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError

from .pii_migration import async_sanitize_entry_and_registry

try:
    from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
except ImportError:

    class ConfigEntryAuthFailed(Exception):  # type: ignore[no-redef] # noqa: N818
        pass

    class ConfigEntryNotReady(Exception):  # type: ignore[no-redef] # noqa: N818
        pass


from .api import WhatsAppApiClient
from .const import DOMAIN
from .coordinator import WhatsAppDataUpdateCoordinator  # noqa: F401

_LOGGER = getLogger(__name__)

_SERVICES_REGISTERED = False

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NOTIFY,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.UPDATE,
]

_SERVICES = [
    "send_message",
    "send_poll",
    "send_image",
    "send_document",
    "send_video",
    "send_audio",
    "revoke_message",
    "edit_message",
    "send_list",
    "send_contact",
    "configure_webhook",
    "send_location",
    "send_event",
    "send_reaction",
    "update_presence",
    "send_buttons",
    "search_groups",
    "mark_as_read",
    "get_contacts",
    "check_number",
    "create_group",
    "add_group_participant",
    "remove_group_participant",
    "promote_group_participant",
    "demote_group_participant",
    "leave_group",
    "update_group_subject",
    "update_group_description",
    "update_group_settings",
    "join_group",
    "star_message",
    "unstar_message",
    "pin_message",
    "unpin_message",
    "forward_message",
    "send_status",
    "get_profile_picture",
    "get_contact_info",
    "block_contact",
    "unblock_contact",
    "archive_chat",
    "unarchive_chat",
    "mute_chat",
    "unmute_chat",
    "get_channel_info",
    "follow_channel",
    "unfollow_channel",
    "mute_channel",
    "unmute_channel",
    "add_chat_label",
    "remove_chat_label",
    "mark_as_unread",
    "clear_chat",
    "delete_chat",
    "get_chat_messages",
    "enable_moderation",
    "disable_moderation",
    "warn_user",
    "clear_warnings",
    "import_moderation_config",
    "configure_telegram_bot",
    "add_telegram_mapping",
    "remove_telegram_mapping",
    "set_auto_responder",
    "reset_auto_responder_seen",
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, _config: dict[str, Any]) -> bool:
    """Set up the WhatsApp component and register services early.

    Registering services in async_setup ensures that whatsapp.* actions
    are already known to Home Assistant before automations load and validate,
    preventing spurious 'service_not_found' repairs during startup.
    """
    await async_setup_services(hass)
    return True


from .services_dispatch import make_service_dispatcher  # noqa: E402
from .services_register_a import register_core_services  # noqa: E402
from .services_register_b import register_extended_services  # noqa: E402
from .services_search import make_search_groups_handler  # noqa: E402
from .setup_entry import async_setup_entry as _async_setup_entry_impl  # noqa: E402


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up HA WhatsApp from a config entry."""
    await async_sanitize_entry_and_registry(hass, entry, "WhatsApp")
    return await _async_setup_entry_impl(
        hass,
        entry,
        platforms=PLATFORMS,
        setup_services_cb=async_setup_services,
        update_options_cb=async_update_options,
    )


def get_client_for_account(
    hass: HomeAssistant, account: str | None
) -> WhatsAppApiClient:
    """Get the correct client based on the account (entry_id or unique ID)."""
    clients: dict[str, WhatsAppApiClient] = {
        entry_id: data["client"]
        for entry_id, data in hass.data.get(DOMAIN, {}).items()
        if "client" in data
    }

    if not clients:
        raise ServiceValidationError("No WhatsApp accounts configured")

    # If only one client exists and no account specified, use it
    if account is None:
        if len(clients) == 1:
            return list(clients.values())[0]
        raise ServiceValidationError(
            "Multiple WhatsApp accounts found. "
            "Please specify the 'account' (entry ID or unique ID)."
        )

    # Try mapping by entry_id
    if account in clients:
        return clients[account]

    # Try mapping by unique_id (my_number)
    for entry_id, client in clients.items():
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.unique_id == account:
            return client

    # Fallback to title with ambiguity check
    title_matches: list[tuple[str, WhatsAppApiClient]] = []
    for entry_id, client in clients.items():
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry and entry.title == account:
            title_matches.append((entry_id, client))

    if len(title_matches) > 1:
        raise ServiceValidationError(
            f"Multiple WhatsApp accounts found with title '{account}'. "
            "Please disambiguate by using the entry ID or unique ID instead."
        )

    if len(title_matches) == 1:
        _LOGGER.warning(
            "Using title-based fallback for WhatsApp account '%s'. "
            "Please update your automation to use the entry ID or unique ID "
            "to avoid future collisions.",
            account,
        )
        return title_matches[0][1]

    raise ServiceValidationError(f"WhatsApp account '{account}' not found")


async def async_setup_services(hass: HomeAssistant) -> None:
    """Set up global WhatsApp services."""
    global _SERVICES_REGISTERED
    if _SERVICES_REGISTERED:
        return

    _handle_search_groups = make_search_groups_handler(hass, get_client_for_account)
    _handle_service = make_service_dispatcher(
        hass, get_client_for_account, _handle_search_groups
    )
    (
        _validate_service_targets,
        _validate_poll_options,
        s_account,
        group_participants_schema,
    ) = register_core_services(hass, _handle_service, _handle_search_groups)
    register_extended_services(
        hass,
        _handle_service,
        _validate_service_targets,
        _validate_poll_options,
        s_account,
        group_participants_schema,
    )
    _SERVICES_REGISTERED = True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the WhatsApp integration config entry.

    Called by Home Assistant when the user removes the integration or
    when HA shuts down.  This function:

    * Cancels the polling task and closes the HTTP session.
    * Unloads all platform entities (binary sensor, sensor, notify).
    * Removes all ``whatsapp.*`` services from the service registry.
    * Cleans up ``hass.data`` entries for the removed config entry.

    Args:
        hass: The Home Assistant instance.
        entry: The config entry being unloaded.

    Returns:
        ``True`` if unloading succeeded, ``False`` otherwise.
    """
    data = hass.data[DOMAIN][entry.entry_id]
    client: WhatsAppApiClient = data["client"]
    await client.close()

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    # Keep component-level services registered (they are registered in
    # async_setup so automations/scripts never trigger spurious
    # unknown_service_references repairs during entry reload or retry).
    if not hass.data[DOMAIN]:
        if hass.services.has_service("notify", "whatsapp"):
            hass.services.async_remove("notify", "whatsapp")

    return bool(unload_ok)


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Update options."""
    await hass.config_entries.async_reload(entry.entry_id)
