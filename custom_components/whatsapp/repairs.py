"""Repairs platform for HA WhatsApp.

This module wires up the Home Assistant *Repairs* UI for the WhatsApp
integration.  When the coordinator detects a broken connection or an
expired session it creates a *repair issue*; this module provides the
interactive fix-flow that is displayed when the user clicks "Fix" on
that issue.

Currently implemented issues:
    * ``session_expired`` – The addon is running but the WhatsApp QR
      session has been revoked / logged out.  The repair flow instructs
      the user to re-scan the QR code via the integration's config flow.
    * ``passkey_required`` – WhatsApp is enforcing a passkey ceremony
      during device linking.  The repair flow explains Option 1 (remove
      passkey on phone) and mentions the experimental Baileys fork.

All other unknown issues fall back to a generic :class:`ConfirmRepairFlow`.
"""

from __future__ import annotations

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.components.repairs import ConfirmRepairFlow, RepairsFlow

try:
    from homeassistant.components.repairs import RepairsFlowResult  # type: ignore[attr-defined]
except ImportError:
    from homeassistant.data_entry_flow import FlowResult as RepairsFlowResult  # type: ignore[assignment,no-redef]
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN


class WhatsAppRepairFlow(RepairsFlow):  # type: ignore[misc]
    """Guided fix-flow for WhatsApp integration issues.

    Presents a confirmation or triggers re-auth to let the user re-pair WhatsApp.
    """

    def __init__(self, issue_id: str) -> None:
        """Initialize."""
        super().__init__()
        self.issue_id = issue_id

    async def async_step_init(
        self, _user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Entry point for the repair flow, forwards to the confirmation step.

        Args:
            _user_input: Unused.  Provided for compatibility with the flow
                framework.

        Returns:
            The result of :meth:`async_step_confirm`.
        """
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, str] | None = None
    ) -> RepairsFlowResult:
        """Show a confirmation form and complete the flow when the user confirms.

        Args:
            user_input: ``None`` the first time the form is shown.  When the
                user submits, an empty dict is passed.

        Returns:
            A :class:`~homeassistant.data_entry_flow.FlowResult` that either
            shows the form or creates a completed-entry to close the issue.
        """
        if user_input is not None:
            # If session is expired or connection lost, trigger reauth flow for the entry
            if self.issue_id in ("session_expired", "connection_error_baileys"):
                entries = self.hass.config_entries.async_entries(DOMAIN)
                for entry in entries:
                    self.hass.async_create_task(
                        self.hass.config_entries.flow.async_init(
                            DOMAIN,
                            context={
                                "source": "reauth",
                                "entry_id": entry.entry_id,
                                "unique_id": entry.unique_id,
                            },
                            data=dict(entry.data),
                        )
                    )

            # Clear the issue
            if self.issue_id:
                ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
            return self.async_create_entry(title="", data={})

        return self.async_show_form(step_id="confirm", data_schema=vol.Schema({}))


async def async_setup_repair_flow(
    _hass: HomeAssistant,
    issue_id: str,
    _data: dict[str, str] | None,
) -> RepairsFlow:
    """Create and return the repair flow for a given issue.

    Called by Home Assistant when the user initiates a repair for the
    WhatsApp integration.  The returned :class:`RepairsFlow` drives the
    multi-step fix wizard shown in the UI.

    Args:
        _hass: The Home Assistant instance (unused, but required by the
            platform API).
        issue_id: Identifier of the issue to repair (e.g.
            ``"session_expired"``).
        _data: Optional extra data attached to the issue (unused).

    Returns:
        A :class:`RepairsFlow` appropriate for the given issue.  Falls
        back to a simple :class:`~homeassistant.components.repairs.ConfirmRepairFlow`
        for unknown issues.
    """
    if issue_id in ("session_expired", "connection_error_baileys", "passkey_required"):
        return WhatsAppRepairFlow(issue_id)
    if issue_id.startswith("restart_required_"):
        return RestartConfirmRepairFlow()
    return ConfirmRepairFlow()


class RestartConfirmRepairFlow(RepairsFlow):  # type: ignore[misc]
    """Confirm restarting Home Assistant after an integration update."""

    async def async_step_init(
        self, user_input: dict[str, object] | None = None
    ) -> RepairsFlowResult:
        """Handle the first step of a fix flow."""
        return await self.async_step_confirm(user_input)

    async def async_step_confirm(
        self, user_input: dict[str, object] | None = None
    ) -> RepairsFlowResult:
        """Confirm restarting Home Assistant."""
        if user_input is not None:
            await self.hass.services.async_call("homeassistant", "restart")
            return self.async_create_entry(title="", data={})
        return self.async_show_form(step_id="confirm")
