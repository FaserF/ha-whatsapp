"""Regression tests for issue #150 (479 smax-invalid rejections)."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

from ha_stubs import _build_ha_stub_modules

_build_ha_stub_modules()

from custom_components.whatsapp.api import WhatsAppApiClient  # noqa: E402


def test_ensure_jid_strips_device_suffix() -> None:
    """Device-qualified recipient JIDs must be sent as bare JIDs."""
    client = WhatsAppApiClient(host="http://localhost:8066")

    # Recipient stanzas with :device suffix violate SMAX schema -> rejected 479
    assert (
        client.ensure_jid("49123456789:0@s.whatsapp.net")
        == "49123456789@s.whatsapp.net"
    )
    assert (
        client.ensure_jid("49123456789:5@s.whatsapp.net")
        == "49123456789@s.whatsapp.net"
    )
    assert client.ensure_jid("1234567890:2@lid") == "1234567890@lid"
    assert client.ensure_jid("49123456789:1") == "49123456789@s.whatsapp.net"


def test_ensure_jid_handles_self_and_me() -> None:
    """Target 'self' and 'me' must resolve to bare bot JID."""
    client = WhatsAppApiClient(host="http://localhost:8066")

    # With bot number set in stats
    client.stats["my_number"] = "49151234567:2@s.whatsapp.net"
    assert client.ensure_jid("self") == "49151234567@s.whatsapp.net"
    assert client.ensure_jid("me") == "49151234567@s.whatsapp.net"
    assert client.ensure_jid("SELF") == "49151234567@s.whatsapp.net"
    assert client.is_allowed("self") is True
    assert client.is_allowed("me") is True

    # Without bot number set in stats
    client.stats["my_number"] = None
    assert client.ensure_jid("self") is None
    assert client.ensure_jid("me") is None


def test_ensure_jid_handles_empty_and_none() -> None:
    """Empty and None targets must return safely."""
    client = WhatsAppApiClient(host="http://localhost:8066")
    assert client.ensure_jid(None) is None
    assert client.ensure_jid("") == ""
    assert client.ensure_jid("   ") == "   "


def test_get_my_jid_strips_device_suffix() -> None:
    """get_my_jid must strip any device suffix reported by addon."""
    client = WhatsAppApiClient(host="http://localhost:8066")

    client.stats["my_number"] = "49151234567:0@s.whatsapp.net"
    assert client.get_my_jid() == "49151234567@s.whatsapp.net"

    client.stats["my_number"] = "49151234567:3"
    assert client.get_my_jid() == "49151234567@s.whatsapp.net"

    client.stats["my_number"] = "49151234567"
    assert client.get_my_jid() == "49151234567@s.whatsapp.net"

    client.stats["my_number"] = "Unknown"
    assert client.get_my_jid() is None

    client.stats["my_number"] = None
    assert client.get_my_jid() is None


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


def test_explicit_alias_takes_precedence_over_self_me() -> None:
    """Configured recipient_aliases for self/me must not be overridden."""
    client = WhatsAppApiClient(
        host="http://localhost:8066",
        recipient_aliases={
            "self": "491999888@s.whatsapp.net",
            "ME": "491777666@s.whatsapp.net",
        },
    )
    client.stats["my_number"] = "49151234567@s.whatsapp.net"
    assert client.ensure_jid("self") == "491999888@s.whatsapp.net"
    assert client.ensure_jid("me") == "491777666@s.whatsapp.net"
    # Alias target is not the bot itself, so whitelist still applies.
    client.whitelist = ["49151234567"]
    assert client.is_allowed("self") is False
    client.whitelist = ["491999888"]
    assert client.is_allowed("self") is True


def test_transport_error_with_479_substring_is_retried() -> None:
    """Transient transport errors must retry even if text contains 479."""
    import aiohttp

    client = WhatsAppApiClient(host="http://localhost:8066")
    client.retry_attempts = 1
    func = AsyncMock(side_effect=aiohttp.ClientError("cannot connect 479 smax host"))

    async def run() -> None:
        try:
            await client._send_with_retry(func, "49123@s.whatsapp.net", "hi")
        except Exception:
            pass

    asyncio.run(run())
    assert func.await_count == 2


def test_479_inside_longer_number_is_not_deterministic() -> None:
    """'479' as part of a longer digit string must not fail fast."""
    client = WhatsAppApiClient(host="http://localhost:8066")
    client.retry_attempts = 1
    func = AsyncMock(side_effect=Exception("failed for 49147912345"))

    async def run() -> None:
        try:
            await client._send_with_retry(func, "49123@s.whatsapp.net", "hi")
        except Exception:
            pass

    asyncio.run(run())
    assert func.await_count == 2


def test_479_log_masks_recipient(caplog) -> None:
    """Recipient must be masked in the 479 error log when masking enabled."""
    import logging

    client = WhatsAppApiClient(host="http://localhost:8066", mask_sensitive_data=True)
    client.retry_attempts = 3
    func = AsyncMock(side_effect=Exception("smax-invalid (479)"))
    with caplog.at_level(logging.ERROR):
        try:
            asyncio.run(
                client._send_with_retry(func, "49151234567@s.whatsapp.net", "hi")
            )
        except Exception:
            pass
    assert "49151234567@s.whatsapp.net" not in caplog.text
    assert func.await_count == 1
