"""Exception classes for the HA WhatsApp API client."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError


class WhatsAppAuthError(HomeAssistantError):  # type: ignore[misc]
    """Raised when the API key is invalid."""


class WhatsAppRateLimitError(HomeAssistantError):  # type: ignore[misc]
    """Raised when the API is rate limited (429)."""
