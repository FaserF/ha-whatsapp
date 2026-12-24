"""Unit tests for ApiChatsMixin and ApiCoreMixin."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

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
    headers: dict[str, str] | None = None,
    json_side_effect: Exception | None = None,
) -> MagicMock:
    """Create a mocked aiohttp ClientSession context manager."""
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {"Content-Type": "application/json"}
    if json_side_effect is not None:
        resp.json = AsyncMock(side_effect=json_side_effect)
    else:
        resp.json = AsyncMock(return_value={} if json_data is None else json_data)
    resp.text = AsyncMock(return_value=text_data)

    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=resp)
    ctx.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.post.return_value = ctx
    session.get.return_value = ctx
    session.delete.return_value = ctx
    session.request.return_value = ctx
    session.closed = False

    session_cls = MagicMock()
    session_cls.return_value.__aenter__ = AsyncMock(return_value=session)
    session_cls.return_value.__aexit__ = AsyncMock(return_value=None)
    return session_cls


@pytest.mark.asyncio
async def test_api_chats_mixin_methods() -> None:
    """Test ApiChatsMixin moderation, telegram, diagnostic, and autoresponder calls."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    cls_ok = _mock_session(status=200, json_data={"ok": True})
    with patch("custom_components.whatsapp.api_chats.aiohttp.ClientSession", cls_ok):
        assert await client.clear_warnings("1@g.us", "u1") == {"ok": True}
        assert await client.export_moderation_config("1@g.us") == {"ok": True}
        assert await client.import_moderation_config("1@g.us", {"a": 1}) == {"ok": True}
        assert await client.run_diagnostic() == {"ok": True}
        assert await client.get_telegram_config() == {"ok": True}
        assert await client.update_telegram_config("tok", True) == {"ok": True}
        assert await client.add_telegram_mapping("1@g.us", "-1001") == {"ok": True}
        assert await client.delete_telegram_mapping("m1") == {"ok": True}
        assert await client.set_global_moderation_enabled(True) == {"ok": True}
        assert await client.prepare_update() == {"ok": True}
        assert await client.set_telegram_bridge_enabled(False) == {"ok": True}
        assert await client.get_auto_responder_config() == {"ok": True}
        assert await client.set_auto_responder_config(
            enabled=True,
            start_time="09:00",
            end_time="17:00",
            direct_only=True,
            once_per_contact=True,
            message_template="Away",
        ) == {"ok": True}
        assert await client.set_auto_responder_enabled(False) == {"ok": True}
        assert await client.reset_auto_responder_seen() == {"ok": True}

    # prepare_update swallows exceptions and returns {}
    with patch(
        "custom_components.whatsapp.api_chats.aiohttp.ClientSession",
        side_effect=RuntimeError("boom"),
    ):
        assert await client.prepare_update() == {}

    # Error handling for each endpoint
    cls_500 = _mock_session(status=500, text_data='{"error": "bad"}')
    calls = [
        (client.clear_warnings("1@g.us", "u1"), "Failed to clear warnings"),
        (
            client.export_moderation_config("1@g.us"),
            "Failed to export moderation config",
        ),
        (
            client.import_moderation_config("1@g.us", {}),
            "Failed to import moderation config",
        ),
        (client.run_diagnostic(), "Failed to run diagnostic"),
        (client.get_telegram_config(), "Failed to fetch Telegram config"),
        (client.update_telegram_config("tok"), "Failed to update Telegram config"),
        (
            client.add_telegram_mapping("1@g.us", "-1001"),
            "Failed to add Telegram mapping",
        ),
        (client.delete_telegram_mapping("m1"), "Failed to delete Telegram mapping"),
        (
            client.set_global_moderation_enabled(True),
            "Failed to update global moderation config",
        ),
        (client.set_telegram_bridge_enabled(True), "Failed to toggle Telegram bridge"),
        (client.get_auto_responder_config(), "Failed to fetch auto responder config"),
        (
            client.set_auto_responder_config(enabled=True),
            "Failed to update auto responder config",
        ),
        (
            client.reset_auto_responder_seen(),
            "Failed to reset auto responder seen contacts",
        ),
    ]
    for coro, msg in calls:
        with (
            patch(
                "custom_components.whatsapp.api_chats.aiohttp.ClientSession", cls_500
            ),
            pytest.raises(HomeAssistantError, match=msg),
        ):
            await coro


def test_core_jid_whitelist_mask_and_errors() -> None:
    """Test ApiCoreMixin JID parsing, whitelist matching, masking, and error extraction."""
    client = WhatsAppApiClient(
        host="http://localhost:8066",
        api_key="secret",
        whitelist=["", "49111222@s.whatsapp.net", "12345-67890", "+49 333 444"],
        mask_sensitive_data=True,
        ha_base_url="http://ha.local:8123",
    )

    assert client._extract_error('{"detail": "d1"}') == "d1"
    assert client._extract_error('{"error": "e1"}') == "e1"
    assert client._extract_error("plain error") == "plain error"

    assert client.ensure_jid("") == ""
    assert client.ensure_jid("   ") == "   "
    assert client.ensure_jid("4912345:2") == "4912345@s.whatsapp.net"
    assert client.ensure_jid("12345-67890") == "12345-67890@g.us"
    assert client.ensure_jid("120363012345678901") == "120363012345678901@g.us"
    assert client.ensure_jid("49017612345678") == "4917612345678@s.whatsapp.net"
    assert client.ensure_jid("invalid_letters") is None

    assert client.is_allowed("49111222") is True
    assert client.is_allowed("12345-67890") is True
    assert client.is_allowed("49333444") is True
    assert client.is_allowed("49999999") is False
    assert client.is_allowed("invalid_letters") is False

    assert client.mask("") == ""
    assert client.mask("1234") == "****"
    assert client._mask("4912345678") == "491****78"
    assert client._normalize_url("/local/a.png") == "http://ha.local:8123/local/a.png"

    assert client._validate_target("49111222") == "49111222@s.whatsapp.net"
    with pytest.raises(HomeAssistantError, match="not in the whitelist"):
        client._validate_target("49999999")


@pytest.mark.asyncio
async def test_core_request_and_polling_lifecycle() -> None:
    """Test _request, _get_session, start_polling, ensure_polling, and stop_polling."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    # _request 200 JSON, non-JSON fallback, 401, 429, 500
    cls_json = _mock_session(status=200, json_data={"ok": 1})
    with patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_json):
        assert await client._request("GET", "status", params={"x": "1"}) == {"ok": 1}

    cls_text = _mock_session(
        status=200,
        text_data="hello",
        headers={"Content-Type": "text/plain"},
        json_side_effect=ValueError("no json"),
    )
    with patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_text):
        assert await client._request("GET", "/raw") == "hello"

    for status, exc_cls in ((401, WhatsAppAuthError), (429, WhatsAppRateLimitError)):
        cls_err = _mock_session(status=status)
        with (
            patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_err),
            pytest.raises(exc_cls),
        ):
            await client._request("GET", "/err")

    cls_500 = _mock_session(status=500, text_data='{"error": "boom"}')
    with (
        patch("custom_components.whatsapp.api_core.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Failed to do_thing: boom"),
    ):
        await client._request("POST", "/fail", action_name="do_thing")

    # Polling lifecycle + ensure_polling watchdog
    client.ensure_polling()  # disabled -> no-op
    with patch.object(client, "_poll_loop", new_callable=AsyncMock):
        await client.start_polling(interval=1)
        assert client._polling_enabled is True
        await client.start_polling(interval=1)  # already running -> returns early
        client._last_poll_successful_time = time.time() - 500
        client.ensure_polling(interval=1)
        await client.stop_polling()
        assert client._polling_enabled is False
        assert client._polling_task is None


@pytest.mark.asyncio
async def test_poll_loop_branches() -> None:
    """Test _poll_loop handling 200 events, callback exceptions, 401, 429, 500, error."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    received: list[dict[str, Any]] = []

    def _cb(ev: dict[str, Any]) -> None:
        if ev.get("bad"):
            raise RuntimeError("cb failed")
        received.append(ev)

    client.register_callback(_cb)

    responses = [
        _mock_session(
            status=200,
            json_data=[{"type": "msg"}, "not-a-dict", {"bad": True}],
        ),
        _mock_session(status=200, json_side_effect=ValueError("bad json")),
        _mock_session(status=401),
        _mock_session(status=429),
        _mock_session(status=500, text_data="err"),
    ]
    call_idx = 0

    def _next_session(*_args: Any, **_kwargs: Any) -> Any:
        nonlocal call_idx
        if call_idx < len(responses):
            sess = responses[call_idx].return_value
            call_idx += 1
            return sess
        raise asyncio.CancelledError

    with (
        patch(
            "custom_components.whatsapp.api_core.aiohttp.ClientSession",
            side_effect=_next_session,
        ),
        patch(
            "custom_components.whatsapp.api_core.asyncio.sleep",
            new_callable=AsyncMock,
        ),
    ):
        await client._poll_loop(interval=1)

    assert received == [{"type": "msg"}]
