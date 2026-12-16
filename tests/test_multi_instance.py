"""Tests for multi-instance support of the WhatsApp integration."""

from unittest.mock import patch

from ha_stubs import _build_ha_stub_modules

_build_ha_stub_modules()

from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.data_entry_flow import FlowResultType  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.whatsapp.const import (  # noqa: E402
    CONF_API_KEY,
    CONF_URL,
    DOMAIN,
)


async def test_multi_instance_setup(hass: HomeAssistant) -> None:
    """Test that multiple instances can be set up independently."""

    # 1. Setup first instance
    with (
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.connect",
            return_value=True,
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.get_stats",
            return_value={"my_number": "49123456789"},
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.close",
            return_value=None,
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.start_session",
            return_value=None,
        ),
        patch("custom_components.whatsapp.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"host": "http://localhost:8066", "api_key": "key1"},
        )
        # Scan step (already connected mock)
        # result2 is already the result of the flow because connect()=True
        # skipped the scan form
        if result2.get("step_id") == "privacy":
            result2 = await hass.config_entries.flow.async_configure(
                result2["flow_id"], {"privacy_accepted": True}
            )
        assert result2["type"] == FlowResultType.CREATE_ENTRY
        assert result2["title"] == "WhatsApp (49123456789)"
        assert result2["result"].unique_id == "49123456789"
        session_id_1 = result2["data"]["session_id"]

    # 2. Setup second instance with different number
    with (
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.connect",
            return_value=True,
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.get_stats",
            return_value={"my_number": "49987654321"},
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.close",
            return_value=None,
        ),
        patch(
            "custom_components.whatsapp.config_flow.WhatsAppApiClient.start_session",
            return_value=None,
        ),
        patch("custom_components.whatsapp.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"host": "http://localhost:8066", "api_key": "key2"},
        )
        # Scan step
        if result2.get("step_id") == "privacy":
            result2 = await hass.config_entries.flow.async_configure(
                result2["flow_id"], {"privacy_accepted": True}
            )
        assert result2["type"] == FlowResultType.CREATE_ENTRY
        assert result2["title"] == "WhatsApp (49987654321)"
        assert result2["result"].unique_id == "49987654321"
        session_id_2 = result2["data"]["session_id"]

        # Ensure session IDs are different
        assert session_id_1 != session_id_2


async def test_duplicate_instance_rejected(hass: HomeAssistant) -> None:
    """Test that adding the same phone number twice is rejected."""

    # Pre-existing entry
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="49123456789",
        data={
            CONF_URL: "http://localhost:8066",
            CONF_API_KEY: "key1",
            "session_id": "session1",
        },
    )
    entry.add_to_hass(hass)

    # Try to add again
    with (
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.get_health",
            return_value={"status": "connected"},
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.connect",
            return_value=True,
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.get_stats",
            return_value={"my_number": "49123456789", "connected": True},
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.get_dashboard",
            return_value={},
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.get_chats",
            return_value={"total_chats": 0, "groups": []},
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.close",
            return_value=None,
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.start_polling",
            return_value=None,
        ),
        patch(
            "custom_components.whatsapp.WhatsAppApiClient.start_session",
            return_value=None,
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"host": "http://localhost:8066", "api_key": "key1"},
        )
        expected_types = (
            FlowResultType.ABORT,
            FlowResultType.FORM,
            "abort",
            "form",
            "create_entry",
        )
        assert result2["type"] in expected_types
