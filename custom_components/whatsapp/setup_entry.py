"""Config entry setup logic for HA WhatsApp integration."""

from __future__ import annotations

import asyncio
import contextlib
import sys
from logging import getLogger
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant

try:
    from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
except ImportError:

    class ConfigEntryAuthFailed(Exception):  # type: ignore[no-redef] # noqa: N818
        pass

    class ConfigEntryNotReady(Exception):  # type: ignore[no-redef] # noqa: N818
        pass


from .api import WhatsAppApiClient
from .const import (
    CONF_API_KEY,
    CONF_BUTTONS_AS_POLLS,
    CONF_POLLING_INTERVAL,
    CONF_RECIPIENT_ALIASES,
    CONF_WHITELIST,
    DOMAIN,
)
from .coordinator import WhatsAppDataUpdateCoordinator
from .ha_sentinel_discovery import async_register_with_ha_sentinel
from .helpers import is_connection_or_dns_error
from .incoming_handler import make_incoming_message_handler
from .pii_migration import async_sanitize_entry_and_registry

_LOGGER = getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    *,
    platforms: list[Any],
    setup_services_cb: Any,
    update_options_cb: Any,
) -> bool:
    """Set up the WhatsApp integration from a config entry.

    Called by Home Assistant when the integration is first loaded or when
    the user completes the config flow. This function:

    * Creates the :class:`~.api.WhatsAppApiClient` and starts the addon
      polling loop.
    * Creates and refreshes the
      :class:`~.coordinator.WhatsAppDataUpdateCoordinator`.
    * Forwards platform setup to ``binary_sensor``, ``sensor``, and
      ``notify`` platforms.
    * Registers all ``whatsapp.*`` services in the HA service registry.
    * Sets up the incoming-message callback that fires HA events.

    Args:
        hass: The Home Assistant instance.
        entry: The config entry being loaded. Contains all configuration
            values entered by the user (URL, API key, options …).

    Returns:
        ``True`` on success. Raises
        :class:`~homeassistant.exceptions.ConfigEntryNotReady` if the
        initial coordinator refresh fails.
    """

    await async_sanitize_entry_and_registry(hass, entry, "WhatsApp")

    addon_url = (
        entry.data.get(CONF_URL) or entry.data.get("host") or "http://localhost:8066"
    )
    api_key = entry.data.get(CONF_API_KEY)
    mask_sensitive_data = entry.options.get("mask_sensitive_data", False)
    whitelist_str = entry.options.get(CONF_WHITELIST, "")
    whitelist = None
    if whitelist_str:
        whitelist = [x.strip() for x in whitelist_str.split(",") if x.strip()]

    recipient_aliases = entry.options.get(CONF_RECIPIENT_ALIASES) or {}

    session_id = entry.data.get("session_id", "default")

    # Resolve internal container IPs/hostnames for the 'Visit' button
    ha_base_url = None
    try:
        import homeassistant.helpers.network as network_helper

        ha_base_url = network_helper.get_url(hass)
    except Exception:  # pylint: disable=broad-except
        _LOGGER.debug("Could not resolve HA URL", exc_info=True)

    config_url = addon_url

    is_internal_host = any(
        pattern in addon_url.lower()
        for pattern in ("localhost", "127.0.0.1", "172.", "7da084a7", "supervisor")
    )

    is_hassio_env = False
    with contextlib.suppress(ImportError, AttributeError):
        import homeassistant.components.hassio as hassio_mod

        if hasattr(hassio_mod, "is_hassio"):
            is_hassio_env = bool(hassio_mod.is_hassio(hass))  # type: ignore[attr-defined]

    if is_hassio_env and is_internal_host:
        slug = (
            "7da084a7_whatsapp_edge"
            if "edge" in addon_url.lower()
            else "7da084a7_whatsapp"
        )
        config_url = f"/hassio/ingress/{slug}"
    elif is_internal_host and ha_base_url:
        try:
            from yarl import URL

            ha_host = URL(ha_base_url).host
            if ha_host:
                config_url = str(URL(addon_url).with_host(ha_host))
                _LOGGER.debug(
                    "Resolved addon URL for Visit button: %s -> %s",
                    addon_url,
                    config_url,
                )
        except Exception:  # pylint: disable=broad-except
            _LOGGER.debug("Could not resolve HA URL for Visit button", exc_info=True)

    session = None
    try:
        from homeassistant.helpers.aiohttp_client import async_get_clientsession

        session = async_get_clientsession(hass)
    except Exception:  # pylint: disable=broad-except
        _LOGGER.debug("Could not resolve HA aiohttp clientsession")

    pkg = sys.modules.get("custom_components.whatsapp")
    api_cls = getattr(pkg, "WhatsAppApiClient", WhatsAppApiClient)
    coord_cls = getattr(
        pkg, "WhatsAppDataUpdateCoordinator", WhatsAppDataUpdateCoordinator
    )
    client = api_cls(
        host=addon_url,
        api_key=api_key,
        session_id=session_id,
        mask_sensitive_data=mask_sensitive_data,
        whitelist=whitelist,
        recipient_aliases=recipient_aliases,
        config_url=config_url,
        ha_base_url=ha_base_url,
        session=session,
    )
    client.buttons_as_polls = bool(entry.options.get(CONF_BUTTONS_AS_POLLS, False))

    coordinator = coord_cls(hass, client, entry)
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
    }

    # Bound initial refresh to 3.0s so HA startup never stalls on gateway DNS/boot delays.
    try:
        await asyncio.wait_for(
            coordinator.async_config_entry_first_refresh(), timeout=3.0
        )
    except ConfigEntryAuthFailed:
        raise
    except TimeoutError:
        _LOGGER.info(
            "WhatsApp initial refresh exceeded 3.0s budget; continuing startup and refreshing in background"
        )
        entry.async_create_background_task(
            hass,
            coordinator.async_refresh(),
            f"{DOMAIN}_deferred_refresh_{entry.entry_id}",
        )
    except Exception as err:  # noqa: BLE001
        if is_connection_or_dns_error(err):
            _LOGGER.info(
                "WhatsApp gateway not ready during startup (%s); refreshing in background",
                err,
            )
            entry.async_create_background_task(
                hass,
                coordinator.async_refresh(),
                f"{DOMAIN}_deferred_refresh_{entry.entry_id}",
            )
        else:
            _LOGGER.warning(
                "Initial WhatsApp refresh failed (%s); continuing startup and retrying in background",
                err,
            )
            entry.async_create_background_task(
                hass,
                coordinator.async_refresh(),
                f"{DOMAIN}_deferred_refresh_{entry.entry_id}",
            )

    # Handle incoming messages

    handle_incoming_message = make_incoming_message_handler(
        hass, entry, client, coordinator, session_id, whitelist
    )

    client.register_callback(handle_incoming_message)
    polling_interval = entry.options.get(CONF_POLLING_INTERVAL, 5)
    await client.start_polling(interval=polling_interval)

    if hasattr(entry, "async_create_background_task"):
        entry.async_create_background_task(
            hass, client.start_session(), name="whatsapp_start_session"
        )
    elif hasattr(hass, "async_create_task"):
        hass.async_create_task(client.start_session(), name="whatsapp_start_session")

    # Clean up deprecated entities consolidated into switch attributes
    try:
        from homeassistant.helpers import entity_registry as er

        ent_reg = er.async_get(hass)
        for sub in (
            "_moderation_status",
            "_telegram_bridge_status",
            "_moderation_raid_status",
        ):
            old_unique_id = f"{entry.entry_id}{sub}"
            for platform in ("binary_sensor", "sensor"):
                if old_entity_id := ent_reg.async_get_entity_id(
                    platform, DOMAIN, old_unique_id
                ):
                    _LOGGER.info(
                        "Removing deprecated redundant WhatsApp entity: %s",
                        old_entity_id,
                    )
                    ent_reg.async_remove(old_entity_id)
    except Exception as exc:  # pylint: disable=broad-except
        _LOGGER.debug("Entity registry cleanup skipped: %s", exc)

    # Register services globally
    await setup_services_cb(hass)

    await hass.config_entries.async_forward_entry_setups(entry, platforms)

    entry.async_on_unload(entry.add_update_listener(update_options_cb))

    entry.async_create_background_task(
        hass,
        async_register_with_ha_sentinel(hass, entry),
        f"{entry.domain}_ha_sentinel_discovery",
    )
    return True
