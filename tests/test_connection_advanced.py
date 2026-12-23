"""Advanced connection, URL normalization, polling, and QR state tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from test_connection import mock_aiohttp_post

from custom_components.whatsapp.api import WhatsAppApiClient


@pytest.fixture  # type: ignore[untyped-decorator]
def api_client() -> WhatsAppApiClient:
    """Fixture to create a WhatsAppApiClient instance."""
    return WhatsAppApiClient("http://localhost:8066", "test_key", "default")


def test_normalize_url(api_client: WhatsAppApiClient) -> None:
    """Test URL normalization and /config/www/ translation."""
    api_client.ha_base_url = "http://homeassistant.local:8123"

    # Test remapping of local filesystem paths
    assert (
        api_client._normalize_url("/config/www/image.jpg")
        == "http://homeassistant.local:8123/local/image.jpg"
    )

    # Test that existing /local/ paths work normally
    assert (
        api_client._normalize_url("/local/image.jpg")
        == "http://homeassistant.local:8123/local/image.jpg"
    )

    # Test full URLs are unchanged
    assert (
        api_client._normalize_url("http://example.com/image.jpg")
        == "http://example.com/image.jpg"
    )

    # Test protocol-relative URLs are unchanged
    assert (
        api_client._normalize_url("//example.com/image.jpg")
        == "//example.com/image.jpg"
    )

    # Test empty or None URL
    assert api_client._normalize_url("") == ""


if __name__ == "__main__":
    import asyncio

    async def run() -> None:
        """Sanity check helper."""
        # print("Running comprehensive tests...")
        client = WhatsAppApiClient("http://localhost:8066", "key", "session")
        # Just a sanity check that imports work and methods exist
        methods = [
            "send_message",
            "send_image",
            "send_video",
            "send_poll",
            "revoke_message",
            "edit_message",
            "send_reaction",
            "get_groups",
            "mark_as_read",
            "send_list",
            "send_buttons",
            "send_contact",
            "send_location",
        ]
        for method in methods:
            assert hasattr(client, method), f"Missing method {method}"
        # print("All methods present. Run with pytest for full verification.")

    asyncio.run(run())


def test_was_sent_by_ha_empty(api_client: WhatsAppApiClient) -> None:
    """Returns False when no messages have been tracked."""
    assert api_client.was_sent_by_ha("SOME_ID") is False


def test_was_sent_by_ha_known_id(api_client: WhatsAppApiClient) -> None:
    """Returns True for IDs that are explicitly tracked."""
    api_client._sent_message_ids.append("MSG_001")
    assert api_client.was_sent_by_ha("MSG_001") is True
    assert api_client.was_sent_by_ha("MSG_002") is False


def test_was_sent_by_ha_empty_string(api_client: WhatsAppApiClient) -> None:
    """Returns False for empty/falsy IDs regardless of deque contents."""
    api_client._sent_message_ids.append("REAL_ID")
    assert api_client.was_sent_by_ha("") is False
    assert api_client.was_sent_by_ha(None) is False  # type: ignore[arg-type]


def test_was_sent_by_ha_deque_maxlen(api_client: WhatsAppApiClient) -> None:
    """Deque does not grow beyond maxlen=500 (oldest entries evicted)."""
    for i in range(600):
        api_client._sent_message_ids.append(f"ID_{i}")
    # ID_0 to ID_99 should have been evicted
    assert api_client.was_sent_by_ha("ID_0") is False
    assert api_client.was_sent_by_ha("ID_100") is True
    assert api_client.was_sent_by_ha("ID_599") is True
    assert len(api_client._sent_message_ids) == 500


@pytest.mark.asyncio  # type: ignore[untyped-decorator]
async def test_send_contact_camelcase_payload(api_client: WhatsAppApiClient) -> None:
    """send_contact must use camelCase keys matching the addon /send_contact route."""
    mock_session = mock_aiohttp_post()
    with patch("aiohttp.ClientSession", return_value=mock_session):
        await api_client.send_contact("12345", "John Doe", "4915123456789")
        _, kwargs = mock_session.post.call_args
        payload = kwargs["json"]
        # Addon expects camelCase — snake_case would cause "Missing parameters" 400
        assert "contactName" in payload, "contactName key missing (camelCase required)"
        assert "contactNumber" in payload, (
            "contactNumber key missing (camelCase required)"
        )
        assert "contact_name" not in payload, (
            "contact_name must NOT be sent (snake_case rejected by addon)"
        )
        assert "contact_number" not in payload, (
            "contact_number must NOT be sent (snake_case rejected by addon)"
        )
        assert payload["contactName"] == "John Doe"
        assert payload["contactNumber"] == "4915123456789"


@pytest.mark.asyncio  # type: ignore[untyped-decorator]
async def test_ensure_polling_restarts_stalled_task(
    api_client: WhatsAppApiClient,
) -> None:
    """Watchdog restarts polling task when last successful poll exceeds timeout."""
    import asyncio
    import time

    api_client._polling_enabled = True
    # Simulate a running task that has stalled for 120 seconds
    dummy_task = asyncio.create_task(asyncio.sleep(100))
    api_client._polling_task = dummy_task
    api_client._last_poll_successful_time = time.time() - 120.0

    with patch.object(
        asyncio, "create_task", wraps=asyncio.create_task
    ) as mock_create_task:
        api_client.ensure_polling(interval=5)
        # Old stalled task should be cancelled and a new one created
        assert (
            dummy_task.cancelled() or getattr(dummy_task, "cancelling", lambda: 0)() > 0
        )
        assert mock_create_task.call_count == 1
    # Clean up
    if api_client._polling_task:
        api_client._polling_task.cancel()


@pytest.mark.asyncio  # type: ignore[untyped-decorator]
async def test_get_stats_failure_marks_disconnected(
    api_client: WhatsAppApiClient,
) -> None:
    """When get_stats encounters connection error, connected flag is marked False."""
    api_client.stats["connected"] = True
    api_client._connected = True

    with patch.object(api_client, "_get_session", side_effect=OSError("Network down")):
        stats = await api_client.get_stats()
        assert stats["connected"] is False
        assert api_client._connected is False


@pytest.mark.asyncio  # type: ignore[untyped-decorator]
async def test_get_qr_code_states(api_client: WhatsAppApiClient) -> None:
    """Test get_qr_code handling of ready, waiting, connected, and error states."""
    from collections.abc import AsyncGenerator
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _mock_cm(sess: Any) -> AsyncGenerator[Any, None]:
        yield sess

    # 1. Ready state returns the QR data URL
    mock_ready = mock_aiohttp_post(
        json_data={"status": "qr_ready", "qr": "data:image/png;base64,mockqr"}
    )
    with patch.object(
        api_client, "_get_session", side_effect=lambda: _mock_cm(mock_ready)
    ):
        qr = await api_client.get_qr_code()
        assert qr == "data:image/png;base64,mockqr"

    # 2. Waiting state returns empty string
    mock_waiting = mock_aiohttp_post(json_data={"status": "waiting_for_qr", "qr": None})
    with patch.object(
        api_client, "_get_session", side_effect=lambda: _mock_cm(mock_waiting)
    ):
        qr = await api_client.get_qr_code()
        assert qr == ""

    # 3. Connected state marks connected True and returns empty string
    api_client._connected = False
    mock_connected = mock_aiohttp_post(json_data={"status": "connected", "qr": None})
    with patch.object(
        api_client, "_get_session", side_effect=lambda: _mock_cm(mock_connected)
    ):
        qr = await api_client.get_qr_code()
        assert qr == ""
        assert api_client._connected is True

    # 4. Error state returns empty string
    with patch.object(api_client, "_get_session", side_effect=OSError("Offline")):
        qr = await api_client.get_qr_code()
        assert qr == ""
