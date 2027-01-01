"""Reauth, reconfigure, and safety warning steps for WhatsApp config flow."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.config_entries import ConfigFlowResult

from ..api import WhatsAppApiClient
from ..const import CONF_API_KEY, CONF_URL, DOMAIN

try:
    from homeassistant.helpers import selector
except ImportError:
    from unittest.mock import MagicMock

    selector = MagicMock()  # type: ignore[assignment]

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from ..config_flow_base import BaseConfigFlow

    class _ReauthMixinBase(BaseConfigFlow):
        discovery_info: dict[str, Any]
        session_id: str
        client: WhatsAppApiClient | None

        async def async_create_flow_entry(
            self, my_number: str | None
        ) -> ConfigFlowResult: ...

        async def async_step_scan(
            self, user_input: dict[str, Any] | None = None
        ) -> ConfigFlowResult: ...
else:
    _ReauthMixinBase = object


class WhatsAppDiscoveryReauthMixin(_ReauthMixinBase):
    """Mixin providing reauth, reconfigure, and account warning steps."""

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Handle initiation of re-authentication flow."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context.get("entry_id") or ""
        )
        if not self._reauth_entry:
            # Fall back to matching by session_id or unique_id
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                if entry.data.get("session_id") == entry_data.get("session_id"):
                    self._reauth_entry = entry
                    break
            if not self._reauth_entry:
                entries = self.hass.config_entries.async_entries(DOMAIN)
                if entries:
                    self._reauth_entry = entries[0]

        self.session_id = (
            entry_data.get("session_id")
            or (
                self._reauth_entry.data.get("session_id")
                if self._reauth_entry
                else None
            )
            or "default"
        )
        self.discovery_info[CONF_URL] = (
            entry_data.get(CONF_URL)
            or (self._reauth_entry.data.get(CONF_URL) if self._reauth_entry else None)
            or "http://localhost:8066"
        )
        self.discovery_info[CONF_API_KEY] = (
            entry_data.get(CONF_API_KEY)
            or (
                self._reauth_entry.data.get(CONF_API_KEY)
                if self._reauth_entry
                else None
            )
            or ""
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-auth confirmation and start QR / pairing verification."""
        errors: dict[str, str] = {}
        if user_input is not None:
            # User confirmed they want to re-authenticate / re-pair
            self.client = WhatsAppApiClient(
                host=str(self.discovery_info[CONF_URL]),
                api_key=str(self.discovery_info[CONF_API_KEY]),
                session_id=self.session_id,
            )
            # Reconnect or fetch QR
            return await self.async_step_scan()

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle integration reconfiguration (HA 2024.11+)."""
        reconfig_entry = self._get_reconfigure_entry()
        if not reconfig_entry:
            entries = self.hass.config_entries.async_entries(DOMAIN)
            if entries:
                reconfig_entry = entries[0]

        errors: dict[str, str] = {}
        if user_input is not None:
            clean_api_key = user_input.get(CONF_API_KEY, "").strip()
            self.discovery_info[CONF_URL] = user_input["host"]
            self.discovery_info[CONF_API_KEY] = clean_api_key
            if reconfig_entry:
                self.session_id = reconfig_entry.data.get("session_id", "default")
                self._reauth_entry = reconfig_entry

            self.client = WhatsAppApiClient(
                host=str(user_input["host"]),
                api_key=clean_api_key,
                session_id=self.session_id,
            )
            try:
                await self.client.connect()
            except Exception as e:
                _LOGGER.warning("Reconfigure connect check failed: %s", e)
                errors["base"] = "cannot_connect"
                return self.async_show_form(
                    step_id="reconfigure",
                    description_placeholders={
                        "addon_url": "https://faserf.github.io/hassio-addons/store/whatsapp/",
                    },
                    data_schema=vol.Schema(
                        {
                            vol.Required("host", default=user_input.get("host")): str,
                            vol.Required(
                                CONF_API_KEY, default=clean_api_key
                            ): selector.TextSelector(
                                selector.TextSelectorConfig(
                                    type=selector.TextSelectorType.PASSWORD
                                )
                            ),
                        }
                    ),
                    errors=errors,
                )
            return await self.async_step_scan()

        default_host = (
            reconfig_entry.data.get(CONF_URL, "http://localhost:8066")
            if reconfig_entry
            else "http://localhost:8066"
        )
        default_key = (
            reconfig_entry.data.get(CONF_API_KEY, "") if reconfig_entry else ""
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required("host", default=default_host): str,
                    vol.Required(
                        CONF_API_KEY, default=default_key
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_account_warning(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show warning for new account."""
        return await self._show_safety_warning("new_account", user_input)

    async def async_step_account_warning_fallback(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show warning fallback."""
        return await self._show_safety_warning("fallback", user_input)

    async def _show_safety_warning(
        self, warning_type: str, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display safety warnings before completing setup."""
        if user_input is not None:
            my_number = self.context.get("my_number")
            url = (
                self.discovery_info.get(CONF_URL)
                or self.discovery_info.get("host")
                or ""
            )
            return await self.async_finish_with_privacy(
                title=f"WhatsApp ({my_number})" if my_number else "WhatsApp",
                data={
                    "session_id": self.session_id,
                    CONF_URL: url,
                    CONF_API_KEY: self.discovery_info[CONF_API_KEY],
                    "system_id": self.discovery_info.get("system_id"),
                },
            )

        self.context["warning_type"] = warning_type  # type: ignore[typeddict-unknown-key]
        step_id = (
            "account_warning_fallback"
            if warning_type == "fallback"
            else "account_warning"
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({}),
            description_placeholders={
                "issue_url": "https://github.com/FaserF/ha-whatsapp/issues/59",
                "docs_url": (
                    "https://faserf.github.io/ha-whatsapp/troubleshooting.html"
                    "#6-whatsapp-account-suspended--banned"
                ),
            },
        )
