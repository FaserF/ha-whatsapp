"""Config flow for HA WhatsApp integration."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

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


_LOGGER = logging.getLogger(__name__)

ADDON_STABLE_SLUG = "7da084a7_whatsapp"
ADDON_EDGE_SLUG = "7da084a7_whatsapp_edge"
ADDON_NAME = "WhatsApp"


if TYPE_CHECKING:
    from ..api import WhatsAppApiClient
    from ..config_flow_base import BaseConfigFlow

    class _PairingMixinBase(BaseConfigFlow):
        discovery_info: dict[str, Any]
        session_id: str
        client: WhatsAppApiClient | None
        qr_code: str | None
        pairing_code: str | None

        async def async_step_already_connected(
            self, user_input: dict[str, Any] | None = None
        ) -> ConfigFlowResult: ...
        async def async_create_flow_entry(
            self, my_number: str | None = None
        ) -> ConfigFlowResult: ...
else:
    _PairingMixinBase = object


class WhatsAppPairingMixin(_PairingMixinBase):
    async def async_step_scan(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display the QR code."""
        if not self.client:
            return self.async_abort(reason="unknown")

        # First check if already connected (e.g. from previous session)
        try:
            is_connected = await self.client.connect()
            _LOGGER.debug("Connect check result: %s", is_connected)
            if is_connected:
                _LOGGER.info("Already connected to WhatsApp, presenting choice step")
                return await self.async_step_already_connected()
        except AbortFlow:
            raise
        except Exception as e:
            _LOGGER.debug("Connect check failed with exception: %s", e)
            pass  # Not connected, proceed with QR flow

        try:
            # Trigger browser initialization to get QR
            if not self.qr_code:
                # Trigger session start on addon side (Lazy Init)
                await self.client.start_session()
                for _ in range(10):
                    self.qr_code = await self.client.get_qr_code()
                    if self.qr_code:
                        break
                    await asyncio.sleep(1)
        except ImportError:
            return self.async_abort(reason="missing_dependency")
        except HomeAssistantError as e:
            _LOGGER.warning("Error initializing WhatsApp client: %s", e)
            if "Invalid API Key" in str(e):
                return self.async_abort(reason="invalid_auth")
            return self.async_abort(reason="connection_error")
        except Exception:
            _LOGGER.exception("Unexpected error initializing WhatsApp client")
            return self.async_abort(reason="connection_error")

        if user_input is not None:
            if user_input.get("use_phone_pairing"):
                return await self.async_step_phone_pairing()

            if user_input.get("request_new_qr"):
                # Force restart the session on the addon side to get a fresh QR code
                try:
                    await self.client.delete_session()
                    await self.client.start_session()
                except Exception as e:
                    _LOGGER.error("Failed to regenerate session for new QR: %s", e)
                self.qr_code = None
                await asyncio.sleep(5)
                return await self.async_step_scan()

            # User clicked "Submit" (meaning they scanned it)
            # Poll connection status for up to 30 seconds.
            # WhatsApp performs a rapid stream restart (515) right after QR scan,
            # and initial key/message sync may take up to 20-30 seconds.
            for _attempt in range(30):
                try:
                    if await self.client.connect():
                        _LOGGER.info("Connected to WhatsApp after QR scan submission")
                        stats = await self.client.get_stats()
                        my_number = stats.get("my_number")
                        if my_number:
                            await self.async_set_unique_id(my_number)
                        else:
                            await self.async_set_unique_id(self.session_id)
                        return await self.async_create_flow_entry(my_number)
                except AbortFlow:
                    raise
                except Exception as poll_err:
                    _LOGGER.debug(
                        "Polling connection status after scan submission: %s", poll_err
                    )
                await asyncio.sleep(1)

            # Final safety check: query stats directly if connect() was transient
            try:
                stats = await self.client.get_stats()
                if stats.get("connected") or stats.get("my_number"):
                    _LOGGER.info("Stats confirm connection after QR scan submission")
                    my_number = stats.get("my_number")
                    if my_number:
                        await self.async_set_unique_id(my_number)
                    else:
                        await self.async_set_unique_id(self.session_id)
                    return await self.async_create_flow_entry(my_number)
            except AbortFlow:
                raise
            except Exception as stats_err:
                _LOGGER.debug("Final stats safety check failed: %s", stats_err)

            # Check if the addon detected a passkey ceremony before concluding error
            try:
                dashboard = await self.client.get_dashboard()
                if dashboard.get("passkeyDetected"):
                    return await self.async_step_passkey_warning()
            except Exception as dash_err:
                _LOGGER.debug("Passkey detection dashboard check skipped: %s", dash_err)

            # If verification failed (not connected), show error and let user retry
            self.qr_code = None
            for _i in range(5):
                try:
                    self.qr_code = await self.client.get_qr_code()
                    if self.qr_code:
                        break
                except Exception as qr_err:
                    _LOGGER.debug("QR retry fetch failed: %s", qr_err)
                await asyncio.sleep(1)

            transparent_placeholder = (
                "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAAL"
                "AAAAAABAAEAAAIBRAA7"
            )

            errors = {}
            if not self.qr_code:
                errors["base"] = "qr_timeout"
            else:
                errors["base"] = "connection_error"

            return self.async_show_form(
                step_id="scan",
                data_schema=vol.Schema(
                    {
                        vol.Optional("request_new_qr", default=False): bool,
                        vol.Optional("use_phone_pairing", default=False): bool,
                    }
                ),
                description_placeholders={
                    "qr_image": self.qr_code or transparent_placeholder,
                },
                errors=errors,
            )

        # Get QR Code (Base64 data URI)
        if not self.qr_code:
            # Retry fetching multiple times
            for _i in range(15):  # Try for ~15 seconds
                try:
                    self.qr_code = await self.client.get_qr_code()
                    if self.qr_code:
                        break

                    # If no QR code, check if we actually connected in the background
                    if await self.client.connect():
                        _LOGGER.debug("Connected in background during QR scan")
                        stats = await self.client.get_stats()
                        my_number = stats.get("my_number")
                        if my_number:
                            await self.async_set_unique_id(my_number)
                        return await self.async_create_flow_entry(my_number)
                except Exception as qr_err:
                    _LOGGER.debug("QR polling attempt failed: %s", qr_err)
                await asyncio.sleep(1)

        transparent_placeholder = (
            "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAAL"
            "AAAAAABAAEAAAIBRAA7"
        )

        errors = {}
        if user_input is not None and not self.qr_code:
            errors["base"] = "qr_timeout"

        return self.async_show_form(
            step_id="scan",
            data_schema=vol.Schema(
                {
                    vol.Optional("request_new_qr", default=False): bool,
                    vol.Optional("use_phone_pairing", default=False): bool,
                }
            ),  # No input needed, just "Submit" after scan
            description_placeholders={
                "qr_image": self.qr_code or transparent_placeholder,
            },
            errors=errors,
        )

    async def async_step_passkey_warning(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show passkey warning and let the user choose how to proceed.

        Option 1 (default): Instruct user to disable passkey on phone, then retry.
        Option 2 (checkbox): Attempt the experimental passkey ceremony
        — go to waiting step.
        """
        if user_input is not None:
            if user_input.get("continue_with_passkey"):
                # User chose Option 2: go to the waiting/approval screen
                return await self.async_step_passkey_waiting()
            # User acknowledged Option 1 — abort with instructions
            return self.async_abort(reason="passkey_remove_required")

        return self.async_show_form(
            step_id="passkey_warning",
            data_schema=vol.Schema(
                {
                    vol.Optional("continue_with_passkey", default=False): bool,
                }
            ),
            description_placeholders={
                "baileys_issue_url": "https://github.com/WhiskeySockets/Baileys/issues/2672",
                "qiua_fork_url": "https://github.com/Qiua/Baileys/commit/210740666c5e24a88e53dab7f19329bb336e1525",
                "baileys_pr_url": "https://github.com/WhiskeySockets/Baileys/pull/2676",
            },
        )

    async def async_step_passkey_waiting(
        self, _user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Waiting screen while the passkey ceremony completes on the phone.

        Polls /passkey/status every 3 seconds for up to 120 seconds.
        If connected → finishes setup.
        If still waiting → shows the form again with a status message.
        If timed out or still not connected after form submit → lets the user
        go back to passkey_warning or abort.
        """
        if not self.client:
            return self.async_abort(reason="unknown")

        errors: dict[str, str] = {}

        # Poll the addon a few times before deciding the answer
        for _i in range(40):  # up to ~120 seconds (40 × 3s)
            try:
                status = await self.client.get_passkey_status()
                if status.get("isConnected"):
                    # Passkey ceremony succeeded — complete the setup
                    _LOGGER.info("Passkey ceremony completed — WhatsApp connected")
                    stats = await self.client.get_stats()
                    my_number = stats.get("my_number")
                    if my_number:
                        await self.async_set_unique_id(my_number)
                    return await self.async_create_flow_entry(my_number)
                if not status.get("passkeyWaiting") and not status.get(
                    "passkeyDetected"
                ):
                    # Ceremony no longer active (e.g. timed out on addon side)
                    errors["base"] = "passkey_timeout"
                    break
            except Exception as e:
                _LOGGER.debug("Passkey status poll error: %s", e)

            await asyncio.sleep(3)

        if not errors:
            # Ran through all retries without connecting
            errors["base"] = "passkey_timeout"

        # Show the waiting form again (with error) so user can retry or abort
        return self.async_show_form(
            step_id="passkey_waiting",
            data_schema=vol.Schema({}),
            errors=errors,
        )

    async def async_step_phone_pairing(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle phone pairing."""
        errors: dict[str, str] = {}
        if user_input is not None:
            raw_phone = user_input.get("phone_number", "").strip()
            # Clean all non-digit characters
            digits = "".join(filter(str.isdigit, raw_phone))
            # Handle European national trunk zero e.g. 490151... -> 49151...
            import re

            clean_phone = re.sub(
                r"^(49|43|41|33|44|31|32|34|39|48)0(\d{8,})$", r"\1\2", digits
            )
            # Handle local German/EU zero prefix e.g. 0151... -> 49151...
            if clean_phone.startswith("0") and not clean_phone.startswith("00"):
                clean_phone = f"49{clean_phone[1:]}"
            elif clean_phone.startswith("00"):
                clean_phone = clean_phone[2:]

            try:
                assert self.client is not None
                # If already connected, finish setup immediately
                stats = await self.client.get_stats()
                status = await self.client.get_status()
                if (
                    stats.get("connected")
                    or status.get("connected")
                    or await self.client.connect()
                ):
                    my_number = (
                        stats.get("my_number")
                        or status.get("user", {}).get("id", "").split(":")[0]
                    )
                    if my_number:
                        await self.async_set_unique_id(my_number)
                    else:
                        await self.async_set_unique_id(self.session_id)
                    return await self.async_create_flow_entry(my_number)

                code = await self.client.request_pairing_code(clean_phone)
                if not code and (
                    await self.client.is_connected() or await self.client.connect()
                ):
                    stats = await self.client.get_stats()
                    my_number = stats.get("my_number")
                    if my_number:
                        await self.async_set_unique_id(my_number)
                    else:
                        await self.async_set_unique_id(self.session_id)
                    return await self.async_create_flow_entry(my_number)

                self.pairing_code = code
                return await self.async_step_show_pairing_code()
            except Exception as e:
                _LOGGER.error("Failed to request pairing code: %s", e)
                errors["base"] = "connection_error"

        return self.async_show_form(
            step_id="phone_pairing",
            data_schema=vol.Schema(
                {
                    vol.Required("phone_number"): str,
                }
            ),
            errors=errors,
        )

    async def async_step_show_pairing_code(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display the pairing code."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                assert self.client is not None
                connected = False
                my_number = None

                # Retry up to 15s to allow Baileys auth handshake to settle
                for _ in range(15):
                    stats = await self.client.get_stats()
                    status = await self.client.get_status()
                    connected = bool(
                        stats.get("connected")
                        or status.get("connected")
                        or await self.client.connect()
                    )
                    my_number = (
                        stats.get("my_number")
                        or status.get("user", {}).get("id", "").split(":")[0]
                    )
                    if connected and my_number:
                        break
                    await asyncio.sleep(1)

                if connected:
                    if my_number:
                        await self.async_set_unique_id(my_number)
                    else:
                        await self.async_set_unique_id(self.session_id)
                    return await self.async_create_flow_entry(my_number)
            except Exception as e:
                _LOGGER.debug("Error verifying phone pairing connection: %s", e)
            errors["base"] = "connection_error"

        raw_code = getattr(self, "pairing_code", "N/A")
        clean_code = raw_code if raw_code and raw_code != "****" else "N/A"

        return self.async_show_form(
            step_id="show_pairing_code",
            data_schema=vol.Schema({}),
            description_placeholders={"pairing_code": clean_code},
            errors=errors if errors else None,
        )

    @staticmethod
    @callback  # type: ignore[untyped-decorator]
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        from .options import OptionsFlowHandler

        return OptionsFlowHandler(config_entry)

    async def _async_get_addon_manager(self, slug: str) -> Any:
        """Return the addon manager."""
        try:
            from homeassistant.components.hassio import AddonManager  # type: ignore[attr-defined] # noqa: I001

            return AddonManager(self.hass, _LOGGER, slug, ADDON_NAME)
        except (ImportError, AttributeError):
            return None
