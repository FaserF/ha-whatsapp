"""Unit tests for ApiGroupsMixin and ApiGroupAdminMixin."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.whatsapp.api import WhatsAppApiClient


def _mock_session(
    status: int = 200,
    json_data: Any = None,
    text_data: str = "",
) -> MagicMock:
    """Create a mocked aiohttp ClientSession context manager."""
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value={} if json_data is None else json_data)
    resp.text = AsyncMock(return_value=text_data)

    ctx = MagicMock()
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
@pytest.mark.parametrize(
    ("method_name", "args", "err_fragment"),
    [
        ("revoke_group_invite_code", ("123-456",), "Failed to revoke invite code"),
        ("join_group_via_invite", ("INVITE123",), "Failed to join group via invite"),
        ("get_contact_about", ("4912345",), "Failed to get contact status/about"),
        ("block_contact", ("4912345",), "Failed to block contact"),
        ("unblock_contact", ("4912345",), "Failed to unblock contact"),
        ("star_message", ("4912345", "msg-1", True), "Failed to star/unstar message"),
        ("unstar_message", ("4912345", "msg-1"), "Failed to star/unstar message"),
        ("pin_message", ("4912345", "msg-1", 3600), "Failed to pin message"),
        ("unpin_message", ("4912345", "msg-1"), "Failed to unpin message"),
        (
            "forward_message",
            ("4912345", "msg-1", "4999999"),
            "Failed to forward message",
        ),
        ("archive_chat", ("4912345",), "Failed to archive chat"),
        ("unarchive_chat", ("4912345",), "Failed to unarchive chat"),
        ("mute_chat", ("4912345", 60000), "Failed to mute chat"),
        ("unmute_chat", ("4912345",), "Failed to unmute chat"),
    ],
)
async def test_api_groups_mixin_methods(
    method_name: str, args: tuple[Any, ...], err_fragment: str
) -> None:
    """Test ApiGroupsMixin methods on 200, 401, and 500."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    method = getattr(client, method_name)

    cls_ok = _mock_session(status=200, json_data={"ok": True})
    with patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_ok):
        assert await method(*args) == {"ok": True}

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await method(*args)

    cls_500 = _mock_session(status=500, text_data='{"error": "err"}')
    with (
        patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match=err_fragment),
    ):
        await method(*args)


@pytest.mark.asyncio
async def test_get_profile_picture_and_send_status() -> None:
    """Test get_profile_picture and send_status paths."""
    client = WhatsAppApiClient(
        host="http://localhost:8066",
        api_key="secret",
        ha_base_url="http://ha.local:8123",
    )

    cls_pic = _mock_session(
        status=200, json_data={"profile_picture_url": "https://img/pic.jpg"}
    )
    with patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_pic):
        assert await client.get_profile_picture("4912345") == "https://img/pic.jpg"

    cls_404 = _mock_session(status=404)
    with patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_404):
        assert await client.get_profile_picture("4912345") is None

    cls_401 = _mock_session(status=401)
    with (
        patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.get_profile_picture("4912345")

    # send_status with message, relative url, caption
    cls_status = _mock_session(status=200, json_data={"status": "posted"})
    with patch(
        "custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_status
    ):
        res = await client.send_status(
            message="Hi", url="/local/photo.jpg", caption="Cap"
        )
        assert res == {"status": "posted"}
        payload = cls_status.return_value.__aenter__.return_value.post.call_args.kwargs[
            "json"
        ]
        assert payload == {
            "message": "Hi",
            "url": "http://ha.local:8123/local/photo.jpg",
            "caption": "Cap",
        }

    with (
        patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_401),
        pytest.raises(HomeAssistantError, match="Invalid API Key"),
    ):
        await client.send_status(message="Hi")

    cls_500 = _mock_session(status=500, text_data='{"error": "oops"}')
    with (
        patch("custom_components.whatsapp.api_groups.aiohttp.ClientSession", cls_500),
        pytest.raises(HomeAssistantError, match="Failed to post status: oops"),
    ):
        await client.send_status(message="Hi")


@pytest.mark.asyncio
async def test_channel_and_label_methods() -> None:
    """Test ApiGroupAdminMixin channel, label, unread, clear/delete, and messages."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    # get_channel_info with invite code vs newsletter JID
    cls_ok = _mock_session(status=200, json_data={"name": "News"})
    with patch(
        "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession", cls_ok
    ):
        assert await client.get_channel_info("INVITE_CODE") == {"name": "News"}
        post_json = cls_ok.return_value.__aenter__.return_value.post.call_args.kwargs[
            "json"
        ]
        assert post_json == {"code": "INVITE_CODE"}

        assert await client.get_channel_info("12345@newsletter") == {"name": "News"}
        post_json_2 = cls_ok.return_value.__aenter__.return_value.post.call_args.kwargs[
            "json"
        ]
        assert post_json_2 == {"number": "12345@newsletter"}

    for method_name, args, err_match in (
        ("get_channel_info", ("INVITE",), "Failed to get channel info"),
        ("follow_channel", ("123@newsletter",), "Failed to follow channel"),
        ("unfollow_channel", ("123@newsletter",), "Failed to unfollow channel"),
        ("mute_channel", ("123@newsletter",), "Failed to mute channel"),
        ("unmute_channel", ("123@newsletter",), "Failed to unmute channel"),
        ("add_chat_label", ("4912345", "lbl-1"), "Failed to add label"),
        ("remove_chat_label", ("4912345", "lbl-1"), "Failed to remove label"),
        ("mark_as_unread", ("4912345",), "Failed to mark chat as unread"),
        ("clear_chat", ("4912345",), "Failed to clear chat"),
        ("delete_chat", ("4912345",), "Failed to delete chat"),
        ("get_chat_messages", ("4912345", 25), "Failed to fetch chat messages"),
    ):
        method = getattr(client, method_name)
        with patch(
            "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession", cls_ok
        ):
            assert await method(*args) == {"name": "News"}

        cls_401 = _mock_session(status=401)
        with (
            patch(
                "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession",
                cls_401,
            ),
            pytest.raises(HomeAssistantError, match="Invalid API Key"),
        ):
            await method(*args)

        cls_500 = _mock_session(status=500, text_data='{"error": "bad"}')
        with (
            patch(
                "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession",
                cls_500,
            ),
            pytest.raises(HomeAssistantError, match=err_match),
        ):
            await method(*args)


@pytest.mark.asyncio
async def test_moderation_methods_in_group_admin() -> None:
    """Test moderation endpoints in ApiGroupAdminMixin."""
    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")

    cls_ok = _mock_session(status=200, json_data={"ok": True})
    with patch(
        "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession", cls_ok
    ):
        assert await client.get_moderation_config() == {"ok": True}
        assert await client.update_moderation_config(
            global_enabled=True, group_id="1@g.us", group_config={"enabled": True}
        ) == {"ok": True}
        assert await client.enable_group_moderation("1@g.us") == {"ok": True}
        assert await client.disable_group_moderation("1@g.us") == {"ok": True}
        assert await client.warn_user("1@g.us", "4912345", "spam") == {"ok": True}

    cls_500 = _mock_session(status=500, text_data='{"error": "err"}')
    for call, err_match in (
        (client.get_moderation_config(), "Failed to fetch moderation config"),
        (
            client.update_moderation_config(global_enabled=False),
            "Failed to update moderation config",
        ),
        (
            client.enable_group_moderation("1@g.us"),
            "Failed to enable group moderation",
        ),
        (
            client.disable_group_moderation("1@g.us"),
            "Failed to disable group moderation",
        ),
        (client.warn_user("1@g.us", "4912345"), "Failed to warn user"),
    ):
        with (
            patch(
                "custom_components.whatsapp.api_group_admin.aiohttp.ClientSession",
                cls_500,
            ),
            pytest.raises(HomeAssistantError, match=err_match),
        ):
            await call
