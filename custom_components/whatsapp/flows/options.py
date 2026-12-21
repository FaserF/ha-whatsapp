"""Config flow for HA WhatsApp integration."""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any
from urllib.parse import urlparse

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.exceptions import HomeAssistantError

try:
    from homeassistant.helpers import selector
except ImportError:
    from unittest.mock import MagicMock

    selector = MagicMock()  # type: ignore[assignment]
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from ..api import WhatsAppApiClient
from ..config_flow_base import BaseConfigFlow, BaseOptionsFlow
from ..const import (
    CONF_API_KEY,
    CONF_BUTTONS_AS_POLLS,
    CONF_MARK_AS_READ,
    CONF_POLLING_INTERVAL,
    CONF_RECIPIENT_ALIASES,
    CONF_RETRY_ATTEMPTS,
    CONF_SELF_MESSAGES,
    CONF_URL,
    CONF_WHITELIST,
    DEFAULT_PORT,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

ADDON_STABLE_SLUG = "7da084a7_whatsapp"
ADDON_EDGE_SLUG = "7da084a7_whatsapp_edge"
ADDON_NAME = "WhatsApp"



class OptionsFlowHandler(BaseOptionsFlow):  # type: ignore[misc]
    """WhatsApp Options Flow Handler."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    def _get_schema(self) -> vol.Schema:
        """Return the options schema."""
        return vol.Schema(
            {
                vol.Required(
                    CONF_API_KEY,
                    default=self._config_entry.data.get(CONF_API_KEY),
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Optional(
                    "debug_payloads",
                    default=self._config_entry.options.get("debug_payloads", False),
                ): bool,
                vol.Optional(
                    CONF_POLLING_INTERVAL,
                    default=self._config_entry.options.get(CONF_POLLING_INTERVAL, 5),
                ): vol.All(int, vol.Range(min=5)),
                vol.Optional(
                    "mask_sensitive_data",
                    default=self._config_entry.options.get(
                        "mask_sensitive_data", False
                    ),
                ): bool,
                vol.Optional(
                    CONF_MARK_AS_READ,
                    default=self._config_entry.options.get(CONF_MARK_AS_READ, False),
                ): bool,
                vol.Optional(
                    CONF_RETRY_ATTEMPTS,
                    default=self._config_entry.options.get(CONF_RETRY_ATTEMPTS, 2),
                ): vol.All(int, vol.Range(min=0, max=10)),
                vol.Optional(
                    CONF_WHITELIST,
                    description={
                        "suggested_value": self._config_entry.options.get(
                            CONF_WHITELIST, ""
                        )
                    },
                ): vol.Any(None, str),
                vol.Optional(
                    CONF_RECIPIENT_ALIASES,
                    default=self._config_entry.options.get(CONF_RECIPIENT_ALIASES, {}),
                ): selector.ObjectSelector(),
                vol.Optional(
                    CONF_SELF_MESSAGES,
                    default=self._config_entry.options.get(CONF_SELF_MESSAGES, False),
                ): bool,
                vol.Optional(
                    CONF_BUTTONS_AS_POLLS,
                    default=self._config_entry.options.get(
                        CONF_BUTTONS_AS_POLLS, False
                    ),
                ): bool,
                vol.Optional("reset_session", default=False): bool,
            }
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # Handle API Key Update
            raw_key = user_input.get(CONF_API_KEY)
            new_key = raw_key.strip() if isinstance(raw_key, str) else raw_key
            current_key = self._config_entry.data.get(CONF_API_KEY)

            if new_key and new_key != current_key:
                if not re.match(r"^[a-zA-Z0-9_\-]{8,128}$", new_key):
                    errors["base"] = "invalid_api_key_format"
                    return self.async_show_form(
                        step_id="init",
                        data_schema=self._get_schema(),
                        errors=errors,
                    )

                # Validate new key
                host = self._config_entry.data.get(CONF_URL, "")
                test_client = WhatsAppApiClient(host=host, api_key=new_key)
                try:
                    await test_client.connect()
                except HomeAssistantError:
                    errors["base"] = "invalid_auth"
                    # Redisplay form with error
                    return self.async_show_form(
                        step_id="init",
                        data_schema=self._get_schema(),
                        errors=errors,
                    )
                except Exception:
                    _LOGGER.exception("Unexpected error validation API Key")
                    errors["base"] = "invalid_auth"
                    return self.async_show_form(
                        step_id="init",
                        data_schema=self._get_schema(),
                        errors=errors,
                    )

                # Update the main config entry data (not options)
                new_data = self._config_entry.data.copy()
                new_data[CONF_API_KEY] = new_key
                self.hass.config_entries.async_update_entry(
                    self._config_entry, data=new_data
                )
                _LOGGER.info("WhatsApp API Key updated successfully via Options Flow")

            if user_input.get("reset_session"):
                try:
                    # Call DELETE /session
                    data = self.hass.data[DOMAIN][self._config_entry.entry_id]
                    client: WhatsAppApiClient = data["client"]
                    # data['client'] may be stale if key changed.
                    # Reload happens on update. returning create_entry triggers it.
                    # Reset session happens before reload.
                    # If key changed, we assume user just wants to fix auth.
                    # If reset_session checked, try it (might fail if old client).
                    # Validated new key, so use fresh client or rely on reload.

                    _LOGGER.info(
                        "Triggering session reset for WhatsApp instance: %s",
                        self._config_entry.entry_id,
                    )
                    await client.delete_session()
                    _LOGGER.info("Session reset request sent successfully")
                except Exception as e:
                    _LOGGER.error("Failed to reset session: %s", e)
                    # Only show error if we didn't just fix the API key
                    # If API key was fixed, maybe the old client failed (expected).
                    if not (new_key and new_key != current_key):
                        errors["base"] = "reset_failed"
                        return self.async_show_form(
                            step_id="init",
                            data_schema=self._get_schema(),
                            errors=errors,
                        )

            # Always remove API Key from options (it belongs in data)
            user_input.pop(CONF_API_KEY, None)

            # Always remove ephemeral reset_session option
            user_input.pop("reset_session", None)

            # Ensure whitelist is stored cleanly (empty string if cleared/None)
            if CONF_WHITELIST in user_input:
                user_input[CONF_WHITELIST] = (user_input[CONF_WHITELIST] or "").strip()
            else:
                user_input[CONF_WHITELIST] = ""

            if CONF_RECIPIENT_ALIASES not in user_input or not isinstance(
                user_input[CONF_RECIPIENT_ALIASES], dict
            ):
                user_input[CONF_RECIPIENT_ALIASES] = {}

            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self._get_schema(),
        )


