"""Notification platform for HA WhatsApp.

This module implements the HA *notify* platform for the WhatsApp
integration.  It registers two complementary notification services:

* :class:`WhatsAppNotificationEntity` – Entity-based notification service
  (the modern HA approach).  Each integration instance registers one
  ``notify`` entity that shows up in the *Notifications* helper.
* :class:`WhatsAppNotificationService` – Legacy
  :class:`~homeassistant.components.notify.BaseNotificationService` kept
  for backwards compatibility with automations that still use
  ``service: notify.whatsapp_<entry_id>``.

Both services support the same message features:

* Sending a plain text message to one or more targets.
* Sending a media file (image, document, video, audio) via the
  ``attachment`` or ``attachments`` keys in ``data``.
* Quoting / replying to an existing message via the ``quote`` or
  ``reply_to`` keys in ``data``.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import homeassistant.helpers.config_validation as cv

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.components.notify import (  # type: ignore[attr-defined]
    ATTR_DATA,
    ATTR_MESSAGE,
    ATTR_TARGET,
    BaseNotificationService,
    NotifyEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import WhatsAppApiClient
from .const import CONF_RETRY_ATTEMPTS, DOMAIN
from .coordinator import WhatsAppDataUpdateCoordinator
from .helpers import format_timestamp

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up WhatsApp notify entity and legacy service."""
    data = hass.data[DOMAIN][entry.entry_id]
    client: WhatsAppApiClient = data["client"]
    coordinator: WhatsAppDataUpdateCoordinator = data["coordinator"]

    # 0. Configure client options
    client.retry_attempts = entry.options.get(CONF_RETRY_ATTEMPTS, 2)

    # 1. Add modern NotifyEntity
    async_add_entities([WhatsAppNotificationEntity(client, entry, coordinator)])

    # 2. Register legacy notify service (notify.whatsapp) if not already registered
    if not hass.services.has_service("notify", "whatsapp"):

        async def async_notify_service(call: Any) -> None:
            """Handle the legacy notify service call with multi-account routing."""
            from . import get_client_for_account

            account = call.data.get("account")
            client_to_use = get_client_for_account(hass, account)

            service_inst = WhatsAppNotificationService(client_to_use)
            await service_inst.async_send_message(
                message=call.data.get(ATTR_MESSAGE, ""),
                target=call.data.get(ATTR_TARGET),
                data=call.data.get(ATTR_DATA),
            )

        hass.services.async_register(
            "notify",
            "whatsapp",
            async_notify_service,
            schema=vol.Schema(
                {
                    vol.Required(ATTR_MESSAGE): cv.string,
                    vol.Optional(ATTR_TARGET): vol.All(cv.ensure_list, [cv.string]),
                    vol.Optional(ATTR_DATA): dict,
                    vol.Optional("account"): cv.string,
                }
            ),
        )


class WhatsAppNotificationEntity(
    CoordinatorEntity[WhatsAppDataUpdateCoordinator],  # type: ignore[misc]
    NotifyEntity,  # type: ignore[misc]
):
    """Entity-based notification service for Home Assistant WhatsApp integration.

    This entity is registered by the integration's main
    :func:`~.async_setup_entry` function and allows automations to send
    WhatsApp messages using the modern ``notify`` entity platform.

    Supported ``data`` keys:
        ``attachment`` (str): URL of a single file to attach.
        ``attachments`` (list[str]): URLs of multiple files to attach.
        ``quote`` (str): ID of a message to quote / reply to.
        ``reply_to`` (str): Alias for ``quote``.
    """

    _attr_name = None
    _attr_has_entity_name = True
    _attr_translation_key = "whatsapp"
    _attr_unique_id = "whatsapp_notify"
    _attr_state: str | None = None  # type: ignore[assignment]

    def __init__(
        self,
        client: WhatsAppApiClient,
        entry: ConfigEntry,
        coordinator: WhatsAppDataUpdateCoordinator,
    ) -> None:
        """Initialise the notification entity.

        Args:
            client: An initialised :class:`~.api.WhatsAppApiClient`
                for sending messages.
            entry: The config entry this entity belongs to.
            coordinator: Used to check connection state before sending.
        """
        super().__init__(coordinator)
        self.client = client
        self._attr_unique_id = f"{entry.entry_id}_notify"
        self._attr_device_info = coordinator.client.get_device_info()
        self._sync_state_from_coordinator()

    def _set_notify_state(self, val: str) -> None:
        """Set notify entity timestamp state compatible with HA core NotifyEntity."""
        self.__dict__.pop("state", None)
        self._NotifyEntity__last_notified_isoformat = val  # type: ignore[attr-defined]
        self._attr_state = val

    def _sync_state_from_coordinator(self) -> None:
        """Derive state timestamp from coordinator metadata if available."""
        current = (
            getattr(self, "_NotifyEntity__last_notified_isoformat", None)
            or self._attr_state
        )
        if current in (None, "unknown", "unavailable", ""):
            stats = (
                (self.coordinator.data or {}).get("stats", {})
                if isinstance(self.coordinator.data, dict)
                else {}
            )
            last_sent = stats.get("last_sent_time") or stats.get("last_message_sent")
            if last_sent and str(last_sent) not in ("None", "unknown", ""):
                self._set_notify_state(str(last_sent))
            elif start_time := stats.get("start_time"):
                ts = format_timestamp(start_time)
                if ts and str(ts) not in ("None", "unknown", ""):
                    self._set_notify_state(str(ts))
            else:
                now_dt = dt_util.utcnow() if hasattr(dt_util, "utcnow") else None
                if now_dt is not None and hasattr(now_dt, "isoformat"):
                    self._set_notify_state(now_dt.isoformat())
                else:
                    self._set_notify_state(datetime.now(UTC).isoformat())

    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._sync_state_from_coordinator()
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        """Handle entity which will be added to Home Assistant."""
        await super().async_added_to_hass()
        self._sync_state_from_coordinator()
        if getattr(self, "hass", None) is not None:
            self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Return True if entity is available."""
        return bool((self.coordinator.data or {}).get("connected", False))

    async def async_send_message(  # type: ignore[override]
        self,
        message: str = "",
        target: list[str] | None = None,
        **kwargs: Any,
    ) -> None:
        """Send a WhatsApp message to one or more targets.

        Accepts an optional ``data`` dict via ``kwargs`` which may contain:

        * ``attachment`` / ``attachments`` – Media URL(s) to attach.
        * ``quote`` / ``reply_to`` – Message ID to quote / reply to.

        Args:
            message: The text body of the message.
            target: List of destination phone numbers or JIDs.  If ``None``,
                the method returns without sending.
            **kwargs: Any additional keyword arguments.  The ``data`` key
                is inspected for attachment and quoting information.
        """
        data = kwargs.get(ATTR_DATA) or {}
        # Support target as kwarg OR inside data
        # (if schema allows, though HA core might reject it in data)
        target_list = target or kwargs.get(ATTR_TARGET) or data.get(ATTR_TARGET)

        if not target_list:
            raise HomeAssistantError(
                "Recipient number is required. Provide it as 'target'."
            )

        if isinstance(target_list, str):
            target_list = [target_list]

        # Ensure we have a list of strings
        recipients: list[str] = list(target_list) if target_list else []

        errors: list[tuple[str, Exception]] = []
        for recipient in recipients:
            try:
                await async_send_whatsapp_message(self.client, recipient, message, data)
            except Exception as err:  # pylint: disable=broad-except
                if len(recipients) == 1:
                    raise
                errors.append((recipient, err))

        if errors:
            raise HomeAssistantError(
                f"Failed to send WhatsApp message to {len(errors)} recipient(s): "
                f"{', '.join(r for r, _ in errors)}"
            )

        now_dt = dt_util.utcnow() if hasattr(dt_util, "utcnow") else None
        if now_dt is not None and hasattr(now_dt, "isoformat"):
            self._attr_state = now_dt.isoformat()
        else:
            self._attr_state = datetime.now(UTC).isoformat()

        if hasattr(self, "_async_record_notification"):
            self._async_record_notification()
        if getattr(self, "hass", None) is not None:
            self.async_write_ha_state()


from .notify_sender import async_send_whatsapp_message  # noqa: E402


class WhatsAppNotificationService(BaseNotificationService):  # type: ignore[misc]
    """Legacy notification service for Home Assistant WhatsApp integration.

    This service is registered by the integration's main
    :func:`~.async_setup_entry` function and allows automations to send
    WhatsApp messages using the legacy ``notify.whatsapp`` service.

    Supported ``data`` keys:
        ``attachment`` (str): URL of a single file to attach.
        ``attachments`` (list[str]): URLs of multiple files to attach.
        ``quote`` (str): ID of a message to quote / reply to.
        ``reply_to`` (str): Alias for ``quote``.
    """

    def __init__(self, client: WhatsAppApiClient) -> None:
        """Initialize the service."""
        self.client = client

    async def async_send_message(self, message: str = "", **kwargs: Any) -> None:
        """Send a WhatsApp message via the legacy notify platform.

        Target phone numbers / JIDs are taken from the ``target`` key inside
        ``kwargs``.

        Supports the same ``data`` keys as
        :meth:`WhatsAppNotificationEntity.async_send_message`:
        attachments, ``quote`` / ``reply_to``.

        Args:
            message: The text body of the message.
            **kwargs: Must include a ``target`` list.  The optional ``data``
                dict is inspected for attachment and quoting information.
        """
        targets = kwargs.get(ATTR_TARGET)
        data = kwargs.get(ATTR_DATA) or {}

        if not targets:
            # Check data for target if top-level target is missing
            targets = data.get(ATTR_TARGET)

        if not targets:
            _LOGGER.error("No target provided for WhatsApp notification")
            return

        if not isinstance(targets, list):
            targets = [targets]

        errors: list[tuple[str, Exception]] = []
        for target in targets:
            try:
                await async_send_whatsapp_message(self.client, target, message, data)
            except Exception as err:  # pylint: disable=broad-except
                if len(targets) == 1:
                    raise
                errors.append((target, err))

        if errors:
            raise HomeAssistantError(
                f"Failed to send WhatsApp message to {len(errors)} recipient(s): "
                f"{', '.join(r for r, _ in errors)}"
            )


async def async_get_service(
    _hass: HomeAssistant,
    _config: ConfigType,
    _discovery_info: DiscoveryInfoType | None = None,
) -> WhatsAppNotificationService | None:
    """Get the WhatsApp notification service (Legacy YAML support)."""
    # This is mainly for legacy/manual setup, but we focus on setup_entry
    return None
