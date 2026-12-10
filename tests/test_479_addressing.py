"""Regression tests for issue #150 (479 smax-invalid rejections)."""

import asyncio
from unittest.mock import AsyncMock

from ha_stubs import _build_ha_stub_modules

_build_ha_stub_modules()

from custom_components.whatsapp.api import WhatsAppApiClient  # noqa: E402


def test_ensure_jid_strips_device_suffix() -> None:
    """Device-qualified recipient JIDs must be sent as bare JIDs."""
    client = WhatsAppApiClient(host="http://localhost:8066")
    assert (
        client.ensure_jid("49123456789:5@s.whatsapp.net")
        == "49123456789@s.whatsapp.net"
    )
    assert client.ensure_jid("123456789012345:12@lid") == "123456789012345@lid"
    # Bare JIDs and group IDs are unchanged.
    assert (
        client.ensure_jid("49123456789@s.whatsapp.net")
        == "49123456789@s.whatsapp.net"
    )
    assert client.ensure_jid("12345-6789@g.us") == "12345-6789@g.us"


def test_get_my_jid_strips_device_suffix() -> None:
    """Own JID reported by the addon may carry a device suffix."""
    client = WhatsAppApiClient(host="http://localhost:8066")
    client.stats["my_number"] = "49123456789:5@s.whatsapp.net"
    assert client.get_my_jid() == "49123456789@s.whatsapp.net"


def test_479_is_not_retried() -> None:
    """479/smax-invalid is deterministic: fail fast, no identical retries."""
    client = WhatsAppApiClient(host="http://localhost:8066")
    client.retry_attempts = 3
    func = AsyncMock(side_effect=Exception("Failed to send: smax-invalid (479)"))

    async def run() -> None:
        try:
            await client._send_with_retry(func, "49123@s.whatsapp.net", "hi")
        except Exception as e:
            assert "479" in str(e)
        else:
            raise AssertionError("expected 479 to be raised")

    asyncio.run(run())
    assert func.await_count == 1
