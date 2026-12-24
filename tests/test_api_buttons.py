"""Unit tests for ApiButtonsMixin (groups, contacts, mark_as_read)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.whatsapp.api import WhatsAppApiClient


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

    session_cls = MagicMock()
    session_cls.return_value.__aenter__ = AsyncMock(return_value=session)
    session_cls.return_value.__aexit__ = AsyncMock(return_value=None)
    return session_cls


@pytest.mark.asyncio
async def test_mark_as_read_paths() -> None:
    """Test mark_as_read success, whitelist check, invalid JID, 401, and 500."""
    client = WhatsAppApiClient(
        host="http://localhost:8066", api_key="secret", whitelist=["49123456"]
    )

    with pytest.raises(HomeAssistantError, match="not in the whitelist"):
        await client.mark_as_read("49999999")

    client_open = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    with pytest.raises(HomeAssistantError, match="Could not parse valid JID"):
        await client_open.mark_as_read("abc")

    # 200 with message_id
    cls_ok = _mock_session(status=200)
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_ok):
        await client_open.mark_as_read("49123456", message_id="msg-1")
        post_kwargs = cls_ok.return_value.__aenter__.return_value.post.call_args.kwargs
        assert post_kwargs["json"] == {
            "number": "49123456@s.whatsapp.net",
            "messageId": "msg-1",
        }

    # 401
    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client_open.mark_as_read("49123456")

    # 500
    cls_500 = _mock_session(status=500, text_data='{"error": "boom"}')
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Failed to mark message as read: boom"),
    ):
        await client_open.mark_as_read("49123456")


@pytest.mark.asyncio
async def test_get_contacts_and_check_number() -> None:
    """Test get_contacts and check_number across status codes and errors."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    # get_contacts 200
    cls_ok = _mock_session(status=200, json_data=[{"jid": "1@s.whatsapp.net"}])
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_ok):
        assert await client.get_contacts() == [{"jid": "1@s.whatsapp.net"}]

    # get_contacts 401
    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.get_contacts()

    # get_contacts 500 -> raises HomeAssistantError
    cls_500 = _mock_session(status=500)
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Addon error 500"),
    ):
        await client.get_contacts()

    # get_contacts network exception -> returns []
    cls_err = _mock_session(side_effect=aiohttp.ClientError("network down"))
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_err):
        assert await client.get_contacts() == []

    # check_number 200 / 401 / 400
    cls_chk = _mock_session(status=200, json_data={"exists": True})
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_chk):
        assert await client.check_number("49123456") == {"exists": True}

    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.check_number("49123456")

    cls_400 = _mock_session(status=400, text_data='{"detail": "bad num"}')
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_400),
        pytest.raises(HomeAssistantError, match="Failed to check number: bad num"),
    ):
        await client.check_number("49123456")


@pytest.mark.asyncio
async def test_create_group_and_get_group_info() -> None:
    """Test create_group and get_group_info including 404/401/500 paths."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    # create_group 200
    cls_ok = _mock_session(status=200, json_data={"id": "123@g.us"})
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_ok):
        assert await client.create_group("My Group", ["49111"]) == {"id": "123@g.us"}

    # create_group 401 / 404 / 500
    for status, match in (
        (401, "Invalid API Key"),
        (404, "endpoint not found"),
        (500, "Failed to create group: err"),
    ):
        cls_err = _mock_session(status=status, text_data='{"error": "err"}')
        with (
            patch(
                "custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_err
            ),
            pytest.raises(HomeAssistantError, match=match),
        ):
            await client.create_group("My Group", ["49111"])

    # get_group_info 200 / 401 / 404 / 500
    cls_info = _mock_session(status=200, json_data={"subject": "Group"})
    with patch(
        "custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_info
    ):
        assert await client.get_group_info("12345-67890") == {"subject": "Group"}

    for status, match in (
        (401, "Invalid API Key"),
        (404, "does not exist"),
        (500, "Failed to get group info: err"),
    ):
        cls_err = _mock_session(status=status, text_data='{"error": "err"}')
        with (
            patch(
                "custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_err
            ),
            pytest.raises(HomeAssistantError, match=match),
        ):
            await client.get_group_info("12345-67890")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method_name", "args", "err_prefix"),
    [
        ("add_group_participants", ("123-456", ["49111"]), "add group participants"),
        (
            "remove_group_participants",
            ("123-456", ["49111"]),
            "remove group participants",
        ),
        ("promote_group_participants", ("123-456", ["49111"]), "promote participants"),
        ("demote_group_participants", ("123-456", ["49111"]), "demote participants"),
        ("leave_group", ("123-456",), "leave group"),
        ("update_group_subject", ("123-456", "New Title"), "update group subject"),
        (
            "update_group_description",
            ("123-456", "New Desc"),
            "update group description",
        ),
        ("get_group_invite_code", ("123-456",), "get invite code"),
    ],
)
async def test_group_management_methods(
    method_name: str, args: tuple[Any, ...], err_prefix: str
) -> None:
    """Test group management methods for 200, 401, and 500 responses."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    method = getattr(client, method_name)

    cls_ok = _mock_session(status=200, json_data={"ok": True})
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_ok):
        assert await method(*args) == {"ok": True}

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await method(*args)

    cls_500 = _mock_session(status=500, text_data='{"error": "fail"}')
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match=f"Failed to {err_prefix}: fail"),
    ):
        await method(*args)


@pytest.mark.asyncio
async def test_update_group_settings() -> None:
    """Test update_group_settings with announce/locked options and error statuses."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    cls_ok = _mock_session(status=200, json_data={"updated": True})
    with patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_ok):
        res = await client.update_group_settings("123-456", announce=True, locked=False)
        assert res == {"updated": True}
        payload = cls_ok.return_value.__aenter__.return_value.post.call_args.kwargs[
            "json"
        ]
        assert payload == {
            "number": "123-456@g.us",
            "announce": True,
            "locked": False,
        }

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.update_group_settings("123-456", announce=False)

    cls_500 = _mock_session(status=500, text_data='{"error": "bad"}')
    with (
        patch("custom_components.whatsapp.api_buttons.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Failed to update group settings: bad"),
    ):
        await client.update_group_settings("123-456", locked=True)
