"""Unit tests for ApiSessionMixin and ApiStatusMixin."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.whatsapp.api import WhatsAppApiClient
from custom_components.whatsapp.api_errors import (
    WhatsAppAuthError,
    WhatsAppRateLimitError,
)


def _mock_session(
    status: int = 200,
    json_data: Any = None,
    text_data: str = "",
    side_effect: Exception | None = None,
) -> MagicMock:
    """Create a mocked aiohttp ClientSession context manager."""
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value={} if json_data is None else json_data)
    resp.text = AsyncMock(return_value=text_data)

    ctx = MagicMock()
    if side_effect is not None:
        ctx.__aenter__ = AsyncMock(side_effect=side_effect)
    else:
        ctx.__aenter__ = AsyncMock(return_value=resp)
    ctx.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.post.return_value = ctx
    session.get.return_value = ctx
    session.delete.return_value = ctx
    session.closed = False
    session.close = AsyncMock()

    session_cls = MagicMock()
    session_cls.return_value.__aenter__ = AsyncMock(return_value=session)
    session_cls.return_value.__aexit__ = AsyncMock(return_value=None)
    return session_cls


@pytest.mark.asyncio
async def test_session_start_and_delete() -> None:
    """Test start_session (success, 401, 500, retry) and delete_session."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    cls_ok = _mock_session(status=200)
    with patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_ok):
        await client.start_session()

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.start_session()

    cls_500 = _mock_session(status=500, text_data="nope")
    with (
        patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Start session failed"),
    ):
        await client.start_session()

    # Transient retry then success
    attempt = 0

    def _retry_session(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal attempt
        attempt += 1
        if attempt == 1:
            return _mock_session(
                side_effect=aiohttp.ClientError("cannot connect")
            ).return_value
        return _mock_session(status=200).return_value

    with (
        patch(
            "custom_components.whatsapp.api_core.aiohttp.ClientSession",
            side_effect=_retry_session,
        ),
        patch(
            "custom_components.whatsapp.api_session.asyncio.sleep",
            new_callable=AsyncMock,
        ),
    ):
        await client.start_session()
    assert attempt == 2

    # Persistent failure raises HomeAssistantError
    cls_dns = _mock_session(side_effect=TimeoutError("timed out"))
    with (
        patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_dns),
        patch(
            "custom_components.whatsapp.api_session.asyncio.sleep",
            new_callable=AsyncMock,
        ),
        pytest.raises(HomeAssistantError, match="Failed to start session"),
    ):
        await client.start_session()

    # delete_session 200 / 401 / 500
    with patch("custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_ok):
        await client.delete_session()

    with (
        patch("custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Failed to delete session"),
    ):
        await client.delete_session()


@pytest.mark.asyncio
async def test_qr_pairing_and_status() -> None:
    """Test get_qr_code, request_pairing_code, get_status, and JID helpers."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    # get_qr_code branches
    for payload, expected in (
        ({"status": "connected"}, ""),
        ({"status": "qr", "qr": "QR_DATA"}, "QR_DATA"),
        ({"status": "waiting_for_qr"}, ""),
        ({"status": "other"}, ""),
    ):
        cls = _mock_session(status=200, json_data=payload)
        with patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls):
            assert await client.get_qr_code() == expected

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_401),
        pytest.raises(WhatsAppAuthError),
    ):
        await client.get_qr_code()

    cls_err = _mock_session(side_effect=RuntimeError("offline"))
    with patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_err):
        assert await client.get_qr_code() == ""

    # request_pairing_code branches
    cls_pair_conn = _mock_session(
        status=200, json_data={"status": "already_connected", "my_number": "49123"}
    )
    with patch(
        "custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_pair_conn
    ):
        assert await client.request_pairing_code("49123") == ""
        assert client.stats["my_number"] == "49123"

    cls_pair_code = _mock_session(status=200, json_data={"code": "ABCD-1234"})
    with patch(
        "custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_pair_code
    ):
        assert await client.request_pairing_code("49123") == "ABCD-1234"

    cls_401_s = _mock_session(status=401)
    with (
        patch(
            "custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_401_s
        ),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.request_pairing_code("49123")

    cls_500_s = _mock_session(status=500, text_data="bad")
    with (
        patch(
            "custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_500_s
        ),
        pytest.raises(HomeAssistantError, match="Failed to request pairing code"),
    ):
        await client.request_pairing_code("49123")

    # get_status 200 / 401 / exception
    cls_st = _mock_session(status=200, json_data={"connected": True})
    with patch("custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_st):
        assert await client.get_status() == {"connected": True}

    with (
        patch(
            "custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_401_s
        ),
        pytest.raises(WhatsAppAuthError),
    ):
        await client.get_status()

    with patch("custom_components.whatsapp.api_session.aiohttp.ClientSession", cls_err):
        assert await client.get_status() == {}

    # get_device_info, get_my_jid, get_admin_jid, disconnect_reason, is_connected
    assert await client.is_connected() is True
    assert client.disconnect_reason is None
    client.stats["my_number"] = "49123:1@s.whatsapp.net"
    assert client.get_my_jid() == "49123@s.whatsapp.net"
    client.stats["my_number"] = "Unknown"
    assert client.get_my_jid() is None
    client.stats["my_number"] = "49123"
    assert client.get_my_jid() == "49123@s.whatsapp.net"
    assert "49123" in client.get_device_info()["name"]

    client.stats["admin_numbers"] = ["49111:2@s.whatsapp.net"]
    assert client.get_admin_jid() == "49111@s.whatsapp.net"
    client.stats["admin_numbers"] = "+49 222 333, 49444"
    assert client.get_admin_jid() == "49222333@s.whatsapp.net"
    client.stats["admin_numbers"] = None
    assert client.get_admin_jid() is None


@pytest.mark.asyncio
async def test_stats_chats_health_dashboard_and_status_mixin() -> None:
    """Test get_stats, get_chats, get_health, get_dashboard, passkey, debug, close."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    client.retry_attempts = 1

    # get_stats 401, 429, 200 without connected -> calls get_status, 500
    with (
        patch(
            "custom_components.whatsapp.api_core.aiohttp.ClientSession",
            _mock_session(status=401),
        ),
        pytest.raises(WhatsAppAuthError),
    ):
        await client.get_stats()

    with (
        patch(
            "custom_components.whatsapp.api_core.aiohttp.ClientSession",
            _mock_session(status=429),
        ),
        pytest.raises(WhatsAppRateLimitError),
    ):
        await client.get_stats()

    with (
        patch(
            "custom_components.whatsapp.api_core.aiohttp.ClientSession",
            _mock_session(status=200, json_data={"sent": 5}),
        ),
        patch.object(
            client,
            "get_status",
            new_callable=AsyncMock,
            return_value={"connected": True},
        ),
    ):
        res = await client.get_stats()
        assert res["sent"] == 5
        assert client._connected is True

    with patch(
        "custom_components.whatsapp.api_core.aiohttp.ClientSession",
        _mock_session(status=500),
    ):
        await client.get_stats()
        assert client._connected is False

    # get_chats list vs dict vs 429 vs 500
    with patch(
        "custom_components.whatsapp.api_core.aiohttp.ClientSession",
        _mock_session(
            status=200,
            json_data=[{"jid": "1@g.us"}, {"jid": "2@s.whatsapp.net"}],
        ),
    ):
        chats = await client.get_chats()
        assert chats["total_chats"] == 2
        assert len(chats["groups"]) == 1

    with patch(
        "custom_components.whatsapp.api_core.aiohttp.ClientSession",
        _mock_session(status=429),
    ):
        assert (await client.get_chats())["initial_chats_received"] is False

    # get_health & get_dashboard & get_passkey_status & get_debug_info
    with patch(
        "custom_components.whatsapp.api_core.aiohttp.ClientSession",
        _mock_session(status=500),
    ):
        assert (await client.get_health())["status"] == "unreachable"
        assert await client.get_dashboard() == {}

    with patch(
        "custom_components.whatsapp.api_status.aiohttp.ClientSession",
        _mock_session(status=200, json_data={"passkeyDetected": True}),
    ):
        assert (await client.get_passkey_status())["passkeyDetected"] is True
        assert (await client.get_debug_info()) == {"passkeyDetected": True}

    with patch(
        "custom_components.whatsapp.api_status.aiohttp.ClientSession",
        _mock_session(side_effect=RuntimeError("err")),
    ):
        assert (await client.get_passkey_status())["passkeyDetected"] is False
        assert await client.get_debug_info() == {}

    # send_message to newsletter strips quote & expiration; 429 retry; close()
    cls_msg = _mock_session(status=200, json_data={"id": "msg-nl"})
    with patch("custom_components.whatsapp.api_status.aiohttp.ClientSession", cls_msg):
        mid = await client.send_message(
            "123@newsletter", "News", quoted_message_id="q1", expiration=60
        )
        assert mid == "msg-nl"
        sent_json = cls_msg.return_value.__aenter__.return_value.post.call_args.kwargs[
            "json"
        ]
        assert "quotedMessageId" not in sent_json
        assert "expiration" not in sent_json

    # _send_with_retry 429 + 500 failure
    with (
        patch(
            "custom_components.whatsapp.api_status.aiohttp.ClientSession",
            _mock_session(status=500, text_data='{"error": "429 limit"}'),
        ),
        patch(
            "custom_components.whatsapp.api_status.asyncio.sleep",
            new_callable=AsyncMock,
        ),
        pytest.raises(HomeAssistantError, match="429 limit"),
    ):
        await client.send_message("4912345", "hi")

    mock_sess = MagicMock()
    mock_sess.closed = False
    mock_sess.close = AsyncMock()
    client._session = mock_sess
    client._owns_session = True
    await client.close()
    mock_sess.close.assert_awaited_once()
