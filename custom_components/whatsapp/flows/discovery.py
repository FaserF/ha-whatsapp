"""Config flow for HA WhatsApp integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.config_entries import ConfigFlowResult

try:
    from homeassistant.helpers import selector
except ImportError:
    from unittest.mock import MagicMock

    selector = MagicMock()  # type: ignore[assignment]
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from ..api import WhatsAppApiClient
from ..const import (
    CONF_API_KEY,
    CONF_URL,
    DEFAULT_PORT,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

ADDON_STABLE_SLUG = "7da084a7_whatsapp"
ADDON_EDGE_SLUG = "7da084a7_whatsapp_edge"
ADDON_NAME = "WhatsApp"


if TYPE_CHECKING:
    from ..config_flow_base import BaseConfigFlow

    class _DiscoveryMixinBase(BaseConfigFlow):
        discovery_info: dict[str, Any]
        session_id: str
        client: WhatsAppApiClient | None

        async def async_step_user(
            self, user_input: dict[str, Any] | None = None
        ) -> ConfigFlowResult: ...
        async def async_step_scan(
            self, user_input: dict[str, Any] | None = None
        ) -> ConfigFlowResult: ...
        async def _async_get_addon_manager(self, slug: str) -> Any: ...
else:
    _DiscoveryMixinBase = object


class WhatsAppDiscoveryMixin(_DiscoveryMixinBase):
    async def async_step_hassio(  # type: ignore[override]
        self, _user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle Hass.io discovery."""
        try:
            from homeassistant.components.hassio import AddonState  # type: ignore[attr-defined] # noqa: I001
        except (ImportError, AttributeError):
            return await self.async_step_user()

        # Check if stable, edge, or local dev add-on is installed
        for slug in [ADDON_STABLE_SLUG, ADDON_EDGE_SLUG, "local_whatsapp"]:
            addon_manager = await self._async_get_addon_manager(slug)
            if addon_manager is None:
                continue
            addon_info = await addon_manager.async_get_addon_info()
            if addon_info.state != AddonState.NOT_INSTALLED:
                # Already installed, pre-fill info and go to user step
                await self._async_prefill_addon_info(slug)
                return await self.async_step_user()

        # Neither installed, ask user
        return await self.async_step_hassio_confirm()

    async def _async_prefill_addon_info(self, slug: str) -> None:
        """Pre-fill addon info from Supervisor."""
        addon_manager = await self._async_get_addon_manager(slug)
        try:
            addon_info = await addon_manager.async_get_addon_info()
            # Supervisor hostnames use hyphens, slugs might use underscores
            host = slug.replace("_", "-")
            port = DEFAULT_PORT

            if addon_info.network:
                # Find port for 8066 (internal)
                for internal, external in addon_info.network.items():
                    if internal.startswith(f"{DEFAULT_PORT}/"):
                        port = external
                        break

            self.discovery_info["host"] = f"http://{host}:{port}"
            self.discovery_info[CONF_URL] = f"http://{host}:{port}"

            # Also check for api_key in options or read from /data/.api_token
            if addon_info.options and (api_key := addon_info.options.get(CONF_API_KEY)):
                self.discovery_info[CONF_API_KEY] = api_key
            else:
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

            _LOGGER.debug("Pre-filled addon info: %s", self.discovery_info)
        except Exception as e:
            _LOGGER.warning("Could not pre-fill addon info: %s", e)

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm installation of the official addon."""
        errors: dict[str, str] = {}
        if user_input is not None:
            # Install selected addon
            slug = (
                ADDON_EDGE_SLUG
                if user_input.get("version") == "edge"
                else ADDON_STABLE_SLUG
            )
            addon_manager = await self._async_get_addon_manager(slug)
            try:
                await addon_manager.async_install_addon()
                await addon_manager.async_start_addon()
            except Exception as e:
                _LOGGER.error("Failed to install WhatsApp addon (%s): %s", slug, e)
                errors["base"] = "addon_install_error"
                return self.async_show_form(
                    step_id="hassio_confirm",
                    data_schema=vol.Schema(
                        {
                            vol.Required("version", default="stable"): vol.In(
                                {"stable": "Stable", "edge": "Edge (Development)"}
                            )
                        }
                    ),
                    errors=errors,
                )
            # After installation, pre-fill info
            await self._async_prefill_addon_info(slug)
            return await self.async_step_user()

        return self.async_show_form(
            step_id="hassio_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required("version", default="stable"): vol.In(
                        {"stable": "Stable", "edge": "Edge (Development)"}
                    )
                }
            ),
            description_placeholders={"addon_name": ADDON_NAME},
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:  # type: ignore[override]
        """Handle zeroconf discovery."""
        host = discovery_info.host
        port = discovery_info.port
        properties = discovery_info.properties

        def decode_property(key: str) -> str | None:
            value = properties.get(key)
            if isinstance(value, bytes):
                return value.decode("utf-8")
            return str(value) if value is not None else None

        system_id = decode_property("system_id")
        api_key = decode_property("api_key")

        # Pre-fill discovery info
        suggested_url = f"http://{host}:{port}"
        self.discovery_info[CONF_URL] = suggested_url
        self.discovery_info["system_id"] = system_id
        self.discovery_info[CONF_API_KEY] = api_key

        def _normalize_host_port(url_or_host: str) -> str:
            s = url_or_host.strip()
            if not s.startswith(("http://", "https://")):
                s = "http://" + s
            parsed = urlparse(s)
            netloc = parsed.netloc or parsed.path
            if ":" in netloc:
                h, p = netloc.split(":", 1)
            else:
                h, p = netloc, ("443" if parsed.scheme == "https" else "80")
            if h in ("localhost", "127.0.0.1", "0.0.0.0"):
                h = "localhost"
            return f"{h}:{p}"

        disc_host_port = _normalize_host_port(suggested_url)

        # Check existing entries for matching system_id or host/port
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            entry_sys_id = entry.data.get("system_id")
            if system_id and entry_sys_id == system_id:
                return self.async_abort(reason="already_configured")

            entry_url = entry.data.get(CONF_URL) or entry.data.get("host") or ""
            if entry_url and _normalize_host_port(entry_url) == disc_host_port:
                if system_id and not entry_sys_id:
                    new_data = dict(entry.data)
                    new_data["system_id"] = system_id
                    self.hass.config_entries.async_update_entry(entry, data=new_data)
                return self.async_abort(reason="already_configured")

        if system_id:
            await self.async_set_unique_id(system_id)
            self._abort_if_unique_id_configured(updates={CONF_URL: suggested_url})
        else:
            # Fallback for older addon versions or if system_id is missing
            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()

        self.context.update(
            {
                "title_placeholders": {"host": suggested_url},
                "hassio_checked": True,  # Avoid jumping to Hassio install step
            }  # type: ignore[typeddict-item]
        )

        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery."""
        url = self.discovery_info.get(CONF_URL) or self.discovery_info.get("host") or ""

        # Always attempt to resolve API key from discovery_info or local token file
        api_key = self.discovery_info.get(CONF_API_KEY) or ""
        if not api_key:
            try:
                import os

                data_dir = "/data" if os.name != "nt" else os.path.abspath("data")
                token_file = os.path.join(data_dir, ".api_token")
                if os.path.exists(token_file):
                    with open(token_file, encoding="utf-8") as f:
                        tok = f.read().strip()
                        if tok:
                            api_key = tok
                            self.discovery_info[CONF_API_KEY] = tok
            except Exception:
                pass

        if user_input is not None:
            return await self.async_step_user(
                {
                    "host": url,
                    CONF_API_KEY: api_key,
                }
            )

        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"host": url},
            data_schema=vol.Schema({}),
        )

    async def async_create_flow_entry(self, my_number: str | None) -> ConfigFlowResult:
        """Create or update the config entry, performing safety check first."""
        reauth_entry = getattr(self, "_reauth_entry", None)
        if not reauth_entry:
            self._abort_if_unique_id_configured()

        show_warning = False
        show_fallback = False

        if not self.client:
            return self.async_abort(reason="unknown")

        # Poll get_chats up to 15 times (~15s) to detect if history sync populates chats
        for _i in range(15):
            try:
                chats = await self.client.get_chats()
                total_chats = int(chats.get("total_chats") or 0)
                initial_chats_received = bool(
                    chats.get("initial_chats_received") or False
                )
                _LOGGER.debug(
                    "Safety warning check: total_chats = %s, initial_received = %s",
                    total_chats,
                    initial_chats_received,
                )
                if total_chats > 0:
                    show_warning = False
                    show_fallback = False
                    break

                if initial_chats_received and total_chats == 0:
                    show_warning = True
                    break
            except Exception as e:
                _LOGGER.debug("Failed to retrieve chat history count: %s", e)
                show_fallback = True
                break
            await asyncio.sleep(1)
        else:
            # Timeout reached. Fall back to current chat count check.
            try:
                chats = await self.client.get_chats()
                total_chats = int(chats.get("total_chats") or 0)
                if total_chats == 0:
                    show_warning = True
                else:
                    show_fallback = False
            except Exception:
                show_fallback = True

        if self.client:
            await self.client.close()

        if (show_warning or show_fallback) and not reauth_entry:
            self.context["my_number"] = my_number  # type: ignore[typeddict-unknown-key]
            wtype = "fallback" if show_fallback else "new_account"
            self.context["warning_type"] = wtype  # type: ignore[typeddict-unknown-key]
            if show_fallback:
                return await self.async_step_account_warning_fallback()
            return await self.async_step_account_warning()

        url = (
            self.discovery_info.get(CONF_URL)
            or self.discovery_info.get("host")
            or (self.client.host if self.client else "http://localhost:8066")
        )
        api_key = self.discovery_info.get(CONF_API_KEY) or (
            self.client.api_key if self.client else ""
        )

        entry_data = {
            "session_id": self.session_id,
            CONF_URL: url,
            CONF_API_KEY: api_key,
            "system_id": self.discovery_info.get("system_id"),
        }

        if reauth_entry:
            return self.async_update_reload_and_abort(
                reauth_entry,
                data=entry_data,
                reason="reauth_successful",
            )

        return await self.async_finish_with_privacy(
            title=f"WhatsApp ({my_number})" if my_number else "WhatsApp",
            data=entry_data,
        )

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
