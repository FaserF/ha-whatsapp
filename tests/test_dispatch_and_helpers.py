"""Unit tests for services_dispatch, helpers, notify_sender, and incoming_handler."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.whatsapp.const import (
    CONF_MARK_AS_READ,
    CONF_SELF_MESSAGES,
    DOMAIN,
    EVENT_MESSAGE_RECEIVED,
    EVENT_MESSAGE_SENT,
)
from custom_components.whatsapp.helpers import (
    classify_baileys_channel,
    extract_group_chats,
    format_timestamp,
    is_connection_or_dns_error,
    is_moderation_active,
    is_telegram_bridge_active,
    normalize_media_url,
)
from custom_components.whatsapp.incoming_handler import make_incoming_message_handler
from custom_components.whatsapp.notify_sender import async_send_whatsapp_message
from custom_components.whatsapp.services_dispatch import make_service_dispatcher


@pytest.mark.asyncio
async def test_service_dispatcher_all_routes_and_errors(hass: MagicMock) -> None:
    """Test make_service_dispatcher routing, multi-target partial failure, and sync."""
    client = MagicMock()
    client.stats = {"sent": 2}
    for name in (
        "send_message",
        "revoke_message",
        "edit_message",
        "set_webhook",
        "set_presence",
        "mark_as_read",
        "get_contacts",
        "check_number",
        "create_group",
        "add_group_participants",
        "remove_group_participants",
        "promote_group_participants",
        "demote_group_participants",
        "leave_group",
        "update_group_subject",
        "update_group_description",
        "update_group_settings",
        "join_group_via_invite",
        "star_message",
        "unstar_message",
        "pin_message",
        "unpin_message",
        "forward_message",
        "send_status",
        "get_profile_picture",
        "get_contact_about",
        "block_contact",
        "unblock_contact",
        "archive_chat",
        "unarchive_chat",
        "mute_chat",
        "unmute_chat",
        "get_channel_info",
        "follow_channel",
        "unfollow_channel",
        "mute_channel",
        "unmute_channel",
        "add_chat_label",
        "remove_chat_label",
        "mark_as_unread",
        "clear_chat",
        "delete_chat",
        "get_chat_messages",
        "enable_group_moderation",
        "disable_group_moderation",
        "warn_user",
        "clear_warnings",
        "import_moderation_config",
        "update_telegram_config",
        "add_telegram_mapping",
        "delete_telegram_mapping",
        "set_auto_responder_config",
        "reset_auto_responder_seen",
    ):
        setattr(client, name, AsyncMock(return_value={"ok": True}))

    coord = MagicMock()
    coord.data = {"stats": {"sent": 1}}
    coord.async_set_updated_data = MagicMock()
    hass.data = {DOMAIN: {"e1": {"client": client, "coordinator": coord}}}

    search_cb = AsyncMock()
    dispatcher = make_service_dispatcher(hass, lambda _h, _a: client, search_cb)

    # Empty target raises
    with pytest.raises(HomeAssistantError, match="At least one target"):
        await dispatcher(SimpleNamespace(service="send_message", data={"target": ""}))

    # Multi-target partial failure collects errors; all-fail raises
    client.send_message = AsyncMock(side_effect=["m1", RuntimeError("fail-t2")])
    partial = await dispatcher(
        SimpleNamespace(
            service="send_message", data={"target": "49111, 49222", "message": "hi"}
        )
    )
    assert partial["message_ids"] == ["m1"]
    assert len(partial["errors"]) == 1
    coord.async_set_updated_data.assert_called()

    client.send_message = AsyncMock(side_effect=RuntimeError("boom"))
    with pytest.raises(HomeAssistantError, match="Failed to send to 2 recipient"):
        await dispatcher(
            SimpleNamespace(
                service="send_message",
                data={"target": ["49111", "49222"], "message": "x"},
            )
        )

    # Dispatch all management services
    service_payloads: list[tuple[str, dict[str, Any]]] = [
        ("revoke_message", {"target": "t", "message_id": "m1"}),
        ("edit_message", {"target": "t", "message_id": "m1", "message": "new"}),
        ("configure_webhook", {"url": "http://x", "enabled": True}),
        ("update_presence", {"target": "t", "presence": "composing"}),
        ("mark_as_read", {"target": "t", "message_id": "m1"}),
        ("search_groups", {"name_filter": "test"}),
        ("get_contacts", {}),
        ("check_number", {"number": "49123"}),
        ("create_group", {"subject": "Grp", "participants": ["49123"]}),
        ("add_group_participant", {"target": "g", "participants": ["p"]}),
        ("remove_group_participant", {"target": "g", "participants": ["p"]}),
        ("promote_group_participant", {"target": "g", "participants": ["p"]}),
        ("demote_group_participant", {"target": "g", "participants": ["p"]}),
        ("leave_group", {"target": "g"}),
        ("update_group_subject", {"target": "g", "subject": "S"}),
        ("update_group_description", {"target": "g", "description": "D"}),
        ("update_group_settings", {"target": "g", "announce": True}),
        ("join_group", {"code": "INV"}),
        ("star_message", {"target": "t", "message_id": "m1"}),
        ("unstar_message", {"target": "t", "message_id": "m1"}),
        ("pin_message", {"target": "t", "message_id": "m1"}),
        ("unpin_message", {"target": "t", "message_id": "m1"}),
        ("forward_message", {"target": "t", "message_id": "m1", "destination": "d"}),
        ("send_status", {"message": "Hi"}),
        ("get_profile_picture", {"target": "t"}),
        ("get_contact_info", {"target": "t"}),
        ("block_contact", {"target": "t"}),
        ("unblock_contact", {"target": "t"}),
        ("archive_chat", {"target": "t"}),
        ("unarchive_chat", {"target": "t"}),
        ("mute_chat", {"target": "t"}),
        ("unmute_chat", {"target": "t"}),
        ("get_channel_info", {"code": "c1"}),
        ("follow_channel", {"target": "c"}),
        ("unfollow_channel", {"target": "c"}),
        ("mute_channel", {"target": "c"}),
        ("unmute_channel", {"target": "c"}),
        ("add_chat_label", {"target": "t", "label_id": "l1"}),
        ("remove_chat_label", {"target": "t", "label_id": "l1"}),
        ("mark_as_unread", {"target": "t"}),
        ("clear_chat", {"target": "t"}),
        ("delete_chat", {"target": "t"}),
        ("get_chat_messages", {"target": "t", "limit": 10}),
        ("enable_moderation", {"target": "g"}),
        ("disable_moderation", {"target": "g"}),
        ("warn_user", {"target": "g", "user_id": "u", "reason": "r"}),
        ("clear_warnings", {"target": "g", "user_id": "u"}),
        ("import_moderation_config", {"target": "g", "config": {}}),
        ("configure_telegram_bot", {"bot_token": "tk", "enabled": True}),
        ("add_telegram_mapping", {"wa_jid": "1@g.us", "tg_chat_id": "-1001"}),
        ("remove_telegram_mapping", {"mapping_id": "m1"}),
        ("set_auto_responder", {"enabled": True}),
        ("reset_auto_responder_seen", {}),
        ("unknown_service", {}),
    ]
    for svc, payload in service_payloads:
        await dispatcher(SimpleNamespace(service=svc, data=payload))
    search_cb.assert_awaited_once()


def test_helpers_edge_cases() -> None:
    """Test helper functions for moderation, telegram, versions, timestamps, URLs."""
    assert is_moderation_active(None) is False
    assert is_moderation_active({"moderation": {"global_enabled": True}}) is True
    assert (
        is_moderation_active({"moderation": {"groups": {"g1": {"enabled": True}}}})
        is True
    )
    assert is_telegram_bridge_active(None) is False
    assert is_telegram_bridge_active({"telegram": {}}) is False
    assert (
        is_telegram_bridge_active(
            {"telegram": {"bot_token": "t", "mappings": [{"enabled": True}]}}
        )
        is True
    )

    assert classify_baileys_channel(None) == "unknown"
    assert classify_baileys_channel("unknown") == "unknown"
    assert classify_baileys_channel("v6.7.0") == "stable"
    assert classify_baileys_channel("6.7.0-rc.1") == "rc"
    assert classify_baileys_channel("6.7.0-beta.1") == "prerelease"
    assert classify_baileys_channel("custom-tag") == "unknown"

    assert format_timestamp(None) is None
    assert format_timestamp(1700000000000) is not None

    assert extract_group_chats({"groups": [{"jid": "1@g.us"}]}) == [{"jid": "1@g.us"}]
    assert extract_group_chats({"groups": "bad"}) == []
    assert extract_group_chats([{"jid": "1@g.us"}, {"jid": "2@s.whatsapp.net"}]) == [
        {"jid": "1@g.us"}
    ]
    assert extract_group_chats("bad") == []

    assert (
        normalize_media_url("/config/www/test.png", "http://ha.local:8123")
        == "http://ha.local:8123/local/test.png"
    )
    assert normalize_media_url("//cdn.example.com/a.png") == "//cdn.example.com/a.png"

    assert is_connection_or_dns_error(TimeoutError("x")) is True
    assert is_connection_or_dns_error(aiohttp.ClientError("x")) is True
    assert is_connection_or_dns_error(RuntimeError("dns failed")) is True
    assert is_connection_or_dns_error(RuntimeError("other")) is False

    from custom_components.whatsapp import helpers as wa_helpers

    # Entity registry sync helpers
    er = MagicMock()
    er.async_get_entity_id.return_value = "switch.wa_mod"
    er.async_get.return_value = SimpleNamespace(disabled_by=None)
    with patch.object(wa_helpers, "async_get_entity_registry", return_value=er):
        wa_helpers.async_sync_entities_by_unique_ids(
            MagicMock(), ["uid1"], False, ("switch",)
        )
        er.async_update_entity.assert_called_once()

    entity = MagicMock()
    entity.hass = MagicMock()
    entity.entity_id = "switch.wa_mod"
    entity.registry_entry = SimpleNamespace(
        disabled_by=wa_helpers.RegistryEntryDisabler.INTEGRATION
    )
    entity.coordinator = SimpleNamespace(data={"moderation": {"global_enabled": True}})
    with patch.object(wa_helpers, "async_get_entity_registry", return_value=er):
        wa_helpers.sync_moderation_registry_enabled(entity)
        wa_helpers.sync_telegram_bridge_registry_enabled(entity)


@pytest.mark.asyncio
async def test_notify_sender_all_media_and_errors() -> None:
    """Test async_send_whatsapp_message branches and validation errors."""
    client = MagicMock()
    for name in (
        "send_location",
        "send_reaction",
        "send_buttons",
        "send_video",
        "send_audio",
        "send_image",
        "send_document",
        "send_message",
    ):
        setattr(client, name, AsyncMock())

    with pytest.raises(HomeAssistantError, match="latitude/longitude missing"):
        await async_send_whatsapp_message(client, "123", "m", {"location": {}})

    with pytest.raises(HomeAssistantError, match="invalid coordinates"):
        await async_send_whatsapp_message(
            client, "123", "m", {"location": {"latitude": "bad", "longitude": "1"}}
        )

    with pytest.raises(HomeAssistantError, match="Invalid reaction payload type"):
        await async_send_whatsapp_message(client, "123", "m", {"reaction": 123})

    with pytest.raises(HomeAssistantError, match="missing 'reaction' field"):
        await async_send_whatsapp_message(client, "123", "m", {"reaction": ""})

    with pytest.raises(HomeAssistantError, match="missing 'message_id' field"):
        await async_send_whatsapp_message(client, "123", "m", {"reaction": "👍"})

    await async_send_whatsapp_message(
        client, "123", "m", {"reaction": {"reaction": "👍", "message_id": "m1"}}
    )
    client.send_reaction.assert_awaited_once_with("123", "👍", "m1")

    await async_send_whatsapp_message(
        client,
        "123",
        "Pick",
        {"inline_keyboard": [[{"text": "Yes", "callback_data": "yes"}]]},
    )
    client.send_buttons.assert_awaited_once()

    await async_send_whatsapp_message(client, "123", "Pick", {"buttons": []})
    await async_send_whatsapp_message(client, "123", "Vid", {"video": "http://v.mp4"})
    await async_send_whatsapp_message(
        client, "123", "Aud", {"audio": "http://a.ogg", "ptt": True}
    )
    await async_send_whatsapp_message(
        client,
        "123",
        "Multi",
        {
            "attachments": [
                "http://x/pic.png",
                "http://x/vid.mp4",
                "http://x/aud.mp3",
                {"url": "http://x/doc.pdf", "file_name": "doc.pdf"},
                {"url": ""},
            ]
        },
    )
    client.send_image.assert_awaited_once()
    assert client.send_video.await_count == 2
    assert client.send_audio.await_count == 2
    client.send_document.assert_awaited_once()


@pytest.mark.asyncio
async def test_incoming_handler_branches(hass: MagicMock) -> None:
    """Test incoming_handler config updates, from_me, echoes, whitelist, buttons."""
    import asyncio

    client = MagicMock()
    client.stats = {"my_number": "49111@s.whatsapp.net", "received": 0}
    client.was_sent_by_ha.return_value = False
    client.is_allowed.return_value = False
    client.mask.side_effect = lambda x: x
    client.mark_as_read = AsyncMock()

    tasks: list[asyncio.Task[Any]] = []
    entry = MagicMock()
    entry.entry_id = "e1"
    entry.options = {CONF_SELF_MESSAGES: True, CONF_MARK_AS_READ: True}
    entry.async_create_background_task.side_effect = lambda _hass, coro, **_kw: (
        tasks.append(asyncio.create_task(coro))
    )

    coord = MagicMock()
    coord.data = {"stats": {}}
    handler = make_incoming_message_handler(
        hass, entry, client, coord, "default", whitelist=["49111"]
    )

    # Non-dict and config_updated
    handler("invalid")  # type: ignore[arg-type]
    handler({"type": "config_updated"})
    hass.async_create_task.assert_called()

    # from_me with self_messages=True and buttonsResponseMessage
    client.is_allowed.return_value = True
    handler(
        {
            "sender": "49222@s.whatsapp.net",
            "from_me": True,
            "id": "m1",
            "raw": {
                "key": {
                    "remoteJid": "49222@s.whatsapp.net",
                    "fromMe": True,
                    "id": "m1",
                },
                "message": {"buttonsResponseMessage": {"selectedButtonId": "btn_1"}},
            },
        }
    )
    events = [c.args[0] for c in hass.bus.async_fire.call_args_list]
    assert EVENT_MESSAGE_SENT in events
    assert EVENT_MESSAGE_RECEIVED in events
    assert "whatsapp_button_pressed" in events

    # Non-fromMe blocked by whitelist
    client.is_allowed.return_value = False
    hass.bus.async_fire.reset_mock()
    handler(
        {
            "sender": "49999@s.whatsapp.net",
            "raw": {"key": {"remoteJid": "49999@s.whatsapp.net", "id": "m2"}},
        }
    )
    hass.bus.async_fire.assert_not_called()

    # Echo loop guard
    client.was_sent_by_ha.return_value = True
    handler(
        {
            "sender": "49999@s.whatsapp.net",
            "raw": {"key": {"remoteJid": "49999@s.whatsapp.net", "id": "m3"}},
        }
    )
    hass.bus.async_fire.assert_not_called()

    if tasks:
        await asyncio.gather(*tasks)
    client.mark_as_read.assert_awaited_once()
