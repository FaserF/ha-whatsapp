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

from .api import WhatsAppApiClient
from .config_flow_base import BaseConfigFlow, BaseOptionsFlow
from .const import (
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


from .flows.discovery import WhatsAppDiscoveryMixin
from .flows.options import OptionsFlowHandler  # noqa: E402, F401
from .flows.pairing import WhatsAppPairingMixin


class ConfigFlow(
    WhatsAppPairingMixin, WhatsAppDiscoveryMixin, BaseConfigFlow, domain=DOMAIN
):  # type: ignore[call-arg, misc]
    """Handle a config flow for HA WhatsApp."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self.discovery_info: dict[str, Any] = {}
        self.session_id = str(uuid.uuid4())
        self.client: WhatsAppApiClient | None = None
        self.qr_code: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        # Check if we are starting fresh (no accounts)
        # If so, we use 'default' as the session_id for better UX
        # with the Addon dashboard
        if not self.hass.config_entries.async_entries(DOMAIN):
            self.session_id = "default"
        from .config_flow_base import is_hassio_environment

        is_hassio_env = is_hassio_environment(self.hass)

        if (
            user_input is None
            and is_hassio_env
            and not self.context.get("hassio_checked")
            and not self.discovery_info.get(CONF_URL)
        ):
            self.context["hassio_checked"] = True  # type: ignore[typeddict-unknown-key]
            return await self.async_step_hassio()

        # Support multiple instances

        errors: dict[str, str] = {}

        # Store host and api_key for scan step
        self.discovery_info = self.discovery_info or {}

        # Auto-discovery attempt: Scan candidates
        suggested_url = f"http://localhost:{DEFAULT_PORT}"

        if self.discovery_info and (
            self.discovery_info.get("host") or self.discovery_info.get(CONF_URL)
        ):
            suggested_url = str(
                self.discovery_info.get("host") or self.discovery_info.get(CONF_URL)
            )
        else:
            candidates = [
                "localhost",
                "7da084a7-whatsapp",  # Standard Slug
                "7da084a7-whatsapp-edge",  # Edge Slug
                "local-whatsapp",  # Local Slug
                "whatsapp",  # Docker
                "addon-whatsapp",  # Supervisor
            ]

            found_host = None

            # Only scan if we are NOT submitting (first load)
            if user_input is None:
                for candidate in candidates:
                    try:
                        _, writer = await asyncio.wait_for(
                            asyncio.open_connection(candidate, DEFAULT_PORT),
                            timeout=0.3,
                        )
                        writer.close()
                        await writer.wait_closed()
                        found_host = candidate
                        _LOGGER.debug("Found reachable host: %s", candidate)
                        break
                    except Exception:
                        continue

                if found_host:
                    suggested_url = f"http://{found_host}:{DEFAULT_PORT}"

        if user_input is None:
            # If CONF_API_KEY is missing from discovery_info,
            # attempt to read token from local disk
            if not self.discovery_info.get(CONF_API_KEY):
                try:
                    import os

                    data_dir = "/data" if os.name != "nt" else os.path.abspath("data")
                    token_file = os.path.join(data_dir, ".api_token")
                    if os.path.exists(token_file):
                        with open(token_file, encoding="utf-8") as f:
                            tok = f.read().strip()
                            if tok:
                                self.discovery_info[CONF_API_KEY] = tok
                except Exception:
                    pass

            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required("host", default=suggested_url): vol.All(
                            str, vol.Length(min=1)
                        ),
                        vol.Required(
                            CONF_API_KEY,
                            default=self.discovery_info.get(CONF_API_KEY) or "",
                        ): selector.TextSelector(
                            selector.TextSelectorConfig(
                                type=selector.TextSelectorType.PASSWORD
                            )
                        ),
                    }
                ),
                description_placeholders={
                    "setup_url": "https://faserf.github.io/ha-whatsapp/"
                },
                errors=errors,
            )

        # If we reach here, user_input must be set
        assert user_input is not None
        clean_api_key = str(user_input[CONF_API_KEY]).strip()
        if not re.match(r"^[a-zA-Z0-9_\-]{8,128}$", clean_api_key):
            errors["base"] = "invalid_api_key_format"
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required("host", default=user_input.get("host")): vol.All(
                            str, vol.Length(min=1)
                        ),
                        vol.Required(
                            CONF_API_KEY, default=user_input.get(CONF_API_KEY)
                        ): selector.TextSelector(
                            selector.TextSelectorConfig(
                                type=selector.TextSelectorType.PASSWORD
                            )
                        ),
                    }
                ),
                description_placeholders={
                    "setup_url": "https://faserf.github.io/ha-whatsapp/"
                },
                errors=errors,
            )

        self.discovery_info[CONF_URL] = user_input["host"]
        self.discovery_info[CONF_API_KEY] = clean_api_key

        self.client = WhatsAppApiClient(
            host=str(user_input["host"]),
            api_key=clean_api_key,
            session_id=self.session_id,
        )

        # Validate connection and Key BEFORE proceeding
        try:
            await self.client.connect()
            # connect() now raises Exception if not 200 OK or invalid auth
        except HomeAssistantError as e:
            from .api import WhatsAppAuthError, WhatsAppRateLimitError

            error_msg = str(e)
            _LOGGER.error("Config Flow Validation Error: %s", error_msg)

            if isinstance(e, WhatsAppAuthError) or "Invalid API Key" in error_msg:
                errors["base"] = "invalid_auth"
            elif isinstance(e, WhatsAppRateLimitError):
                errors["base"] = "rate_limit"
            else:
                errors["base"] = "cannot_connect"

            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required("host", default=user_input.get("host")): vol.All(
                            str, vol.Length(min=1)
                        ),
                        vol.Required(
                            CONF_API_KEY, default=user_input.get(CONF_API_KEY)
                        ): vol.All(str, vol.Length(min=1)),
                    }
                ),
                description_placeholders={
                    "setup_url": "https://faserf.github.io/ha-whatsapp/"
                },
                errors=errors,
            )
        except Exception:
            _LOGGER.exception("Unexpected error in config flow")
            errors["base"] = "unknown"
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required("host", default=user_input.get("host")): vol.All(
                            str, vol.Length(min=1)
                        ),
                        vol.Required(
                            CONF_API_KEY, default=user_input.get(CONF_API_KEY)
                        ): vol.All(str, vol.Length(min=1)),
                    }
                ),
                description_placeholders={
                    "setup_url": "https://faserf.github.io/ha-whatsapp/"
                },
                errors=errors,
            )

        return await self.async_step_scan()

    async def async_step_already_connected(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Present choice when an existing active WhatsApp session is detected."""
        if not self.client:
            return self.async_abort(reason="unknown")

        try:
            stats = await self.client.get_stats()
            my_number = stats.get("my_number") or "Unknown"
        except Exception:
            my_number = "Unknown"

        if user_input is not None:
            action = user_input.get("action")
            if action == "reconnect_new":
                _LOGGER.info(
                    "User requested logout of existing session to pair a new phone"
                )
                try:
                    await self.client.delete_session()
                except Exception as e:
                    _LOGGER.warning("Logout failed during reconnect choice: %s", e)
                self.qr_code = None
                return await self.async_step_scan()
            _LOGGER.info(
                "User confirmed using existing WhatsApp session (%s)", my_number
            )
            if my_number and my_number != "Unknown":
                await self.async_set_unique_id(my_number)
            return await self.async_create_flow_entry(my_number)

        return self.async_show_form(
            step_id="already_connected",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "action", default="use_existing"
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(
                                    value="use_existing",
                                    label=f"Use active session ({my_number})",
                                ),
                                selector.SelectOptionDict(
                                    value="reconnect_new",
                                    label="Log out & pair a new phone (Scan QR)",
                                ),
                            ],
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
            description_placeholders={"phone_number": my_number},
        )


class CannotConnectError(HomeAssistantError):  # type: ignore[misc]
    """Error to indicate we cannot connect."""


class InvalidAuthError(HomeAssistantError):  # type: ignore[misc]
    """Error to indicate there is invalid auth."""
