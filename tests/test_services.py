"""Test the WhatsApp services."""

from unittest.mock import AsyncMock, patch

from ha_stubs import _build_ha_stub_modules

_build_ha_stub_modules()

from homeassistant.core import HomeAssistant  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.whatsapp.const import (  # noqa: E402
    CONF_API_KEY,
    CONF_URL,
    DOMAIN,
)


async def test_services(hass: HomeAssistant) -> None:
    """Test the whatsapp services."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_URL: "http://localhost:8066", CONF_API_KEY: "mock"},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.whatsapp.WhatsAppApiClient") as mock_client_cls:
        mock_instance = mock_client_cls.return_value
        # Mock methods - Unified list
        mock_instance.connect = AsyncMock(return_value=True)
        mock_instance.start_polling = AsyncMock()
        mock_instance.get_stats = AsyncMock(return_value={"connected": True})
        mock_instance.get_status = AsyncMock(return_value={"connected": True})
        mock_instance.get_dashboard = AsyncMock(return_value={})
        mock_instance.get_health = AsyncMock(return_value={"status": "connected"})
        mock_instance.send_message = AsyncMock(return_value="msg_123")
        mock_instance.send_image = AsyncMock(return_value="msg_img_123")
        mock_instance.send_poll = AsyncMock(return_value="msg_poll_123")
        mock_instance.send_location = AsyncMock(return_value="msg_loc_123")
        mock_instance.send_event = AsyncMock(return_value="msg_ev_123")
        mock_instance.send_reaction = AsyncMock(return_value="msg_react_123")
        mock_instance.send_buttons = AsyncMock(return_value="msg_btn_123")
        mock_instance.set_presence = AsyncMock()
        mock_instance.send_list = AsyncMock(return_value="msg_list_123")
        mock_instance.send_contact = AsyncMock(return_value="msg_cnt_123")
        mock_instance.edit_message = AsyncMock(return_value="msg_edit_123")
        mock_instance.revoke_message = AsyncMock(return_value="msg_rev_123")
        mock_instance.set_webhook = AsyncMock()
        mock_instance.send_document = AsyncMock(return_value="msg_doc_123")
        mock_instance.send_video = AsyncMock(return_value="msg_vid_123")
        mock_instance.send_audio = AsyncMock(return_value="msg_aud_123")
        mock_instance.get_contacts = AsyncMock(
            return_value=[{"id": "123@s.whatsapp.net", "name": "John"}]
        )
        mock_instance.check_number = AsyncMock(
            return_value={"number": "12345", "exists": True, "in_contacts": True}
        )
        mock_instance.clear_chat = AsyncMock(return_value={})
        mock_instance.delete_chat = AsyncMock(return_value={})

        # Setup
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        hass.data[DOMAIN][entry.entry_id]["client"] = mock_instance

        # 1. Test send_message
        res = await hass.services.async_call(
            DOMAIN,
            "send_message",
            {"target": "12345", "message": "Hello"},
            blocking=True,
            return_response=True,
        )
        assert res == {"success": True, "message_id": "msg_123"}
        mock_instance.send_message.assert_awaited_with(
            "12345", "Hello", quoted_message_id=None, expiration=None
        )

        # 2. Test send_poll
        await hass.services.async_call(
            DOMAIN,
            "send_poll",
            {
                "target": "12345",
                "question": "Q?",
                "options": ["A", "B"],
                "allow_multiple_responses": True,
            },
            blocking=True,
        )
        mock_instance.send_poll.assert_awaited_with(
            "12345",
            "Q?",
            ["A", "B"],
            quoted_message_id=None,
            expiration=None,
            allow_multiple_responses=True,
        )

        # 3. Test send_image
        await hass.services.async_call(
            DOMAIN,
            "send_image",
            {
                "target": "12345",
                "url": "http://img.jpg",
                "caption": "Cap",
            },
            blocking=True,
        )
        mock_instance.send_image.assert_awaited_with(
            "12345", "http://img.jpg", "Cap", quoted_message_id=None, expiration=None
        )

        # 4. Test send_location
        await hass.services.async_call(
            DOMAIN,
            "send_location",
            {
                "target": "12345",
                "latitude": 1.0,
                "longitude": 2.0,
                "name": "Loc",
            },
            blocking=True,
        )
        mock_instance.send_location.assert_awaited_with(
            "12345", 1.0, 2.0, "Loc", None, quoted_message_id=None, expiration=None
        )

        # 4b. Test send_event
        await hass.services.async_call(
            DOMAIN,
            "send_event",
            {
                "target": "12345",
                "name": "Squash",
                "description": "Fun",
                "date": "2026-07-22T20:00:00",
                "location": "Amsterdam",
            },
            blocking=True,
        )
        mock_instance.send_event.assert_awaited_with(
            "12345",
            "Squash",
            description="Fun",
            date="2026-07-22T20:00:00",
            location="Amsterdam",
            join_link=None,
            is_canceled=False,
            expiration=None,
        )

        # 5. Test send_reaction
        await hass.services.async_call(
            DOMAIN,
            "send_reaction",
            {"target": "12345", "message_id": "ID", "reaction": "Emoji"},
            blocking=True,
        )
        mock_instance.send_reaction.assert_awaited_with("12345", "Emoji", "ID")

        # 6. Test send_buttons
        await hass.services.async_call(
            DOMAIN,
            "send_buttons",
            {
                "target": "12345",
                "message": "Msg",
                "buttons": [{"id": "1", "displayText": "Btn"}],
            },
            blocking=True,
        )
        mock_instance.send_buttons.assert_awaited_with(
            "12345",
            "Msg",
            [{"id": "1", "displayText": "Btn"}],
            None,
            quoted_message_id=None,
            expiration=None,
        )

        # 7. Test update_presence
        await hass.services.async_call(
            DOMAIN,
            "update_presence",
            {"target": "12345", "presence": "composing"},
            blocking=True,
        )
        mock_instance.set_presence.assert_awaited_with("12345", "composing")

        # 8. Test send_list
        await hass.services.async_call(
            DOMAIN,
            "send_list",
            {
                "target": "12345",
                "title": "Menu",
                "text": "Choose",
                "button_text": "Open",
                "sections": [{"title": "S1", "rows": [{"title": "O1", "rowId": "1"}]}],
            },
            blocking=True,
        )
        mock_instance.send_list.assert_awaited_with(
            "12345",
            "Menu",
            "Choose",
            "Open",
            [{"title": "S1", "rows": [{"title": "O1", "rowId": "1"}]}],
            quoted_message_id=None,
            expiration=None,
        )

        # 9. Test send_contact
        await hass.services.async_call(
            DOMAIN,
            "send_contact",
            {
                "target": "12345",
                "name": "Test User",
                "contact_number": "98765",
            },
            blocking=True,
        )
        mock_instance.send_contact.assert_awaited_with("12345", "Test User", "98765")

        # 10. Test configure_webhook
        await hass.services.async_call(
            DOMAIN,
            "configure_webhook",
            {
                "url": "http://ha/hook",
                "enabled": True,
                "token": "123",
            },
            blocking=True,
        )
        mock_instance.set_webhook.assert_awaited_with("http://ha/hook", True, "123")

        # 11. Test revoke_message
        await hass.services.async_call(
            DOMAIN,
            "revoke_message",
            {"target": "12345", "message_id": "MSGID"},
            blocking=True,
        )
        mock_instance.revoke_message.assert_awaited_with("12345", "MSGID")

        # 12. Test edit_message
        await hass.services.async_call(
            DOMAIN,
            "edit_message",
            {"target": "12345", "message_id": "MSGID", "message": "New Text"},
            blocking=True,
        )
        mock_instance.edit_message.assert_awaited_with("12345", "MSGID", "New Text")

        # 13. Test send_document
        await hass.services.async_call(
            DOMAIN,
            "send_document",
            {
                "target": "12345",
                "url": "http://doc.pdf",
                "file_name": "My Doc.pdf",
                "message": "Caption",
            },
            blocking=True,
        )
        mock_instance.send_document.assert_awaited_with(
            "12345",
            "http://doc.pdf",
            "My Doc.pdf",
            "Caption",
            quoted_message_id=None,
            expiration=None,
            mimetype=None,
        )

        # 13b. Test send_document with explicit mimetype and mime_type alias
        await hass.services.async_call(
            DOMAIN,
            "send_document",
            {
                "target": "12345",
                "url": "http://audio.mp3",
                "file_name": "sound.mp3",
                "mimetype": "audio/mpeg",
            },
            blocking=True,
        )
        mock_instance.send_document.assert_awaited_with(
            "12345",
            "http://audio.mp3",
            "sound.mp3",
            None,
            quoted_message_id=None,
            expiration=None,
            mimetype="audio/mpeg",
        )

        await hass.services.async_call(
            DOMAIN,
            "send_document",
            {
                "target": "12345",
                "url": "http://report.pdf",
                "mime_type": "application/pdf",
            },
            blocking=True,
        )
        mock_instance.send_document.assert_awaited_with(
            "12345",
            "http://report.pdf",
            None,
            None,
            quoted_message_id=None,
            expiration=None,
            mimetype="application/pdf",
        )

        # 14. Test send_video
        await hass.services.async_call(
            DOMAIN,
            "send_video",
            {
                "target": "12345",
                "url": "http://vid.mp4",
                "message": "Caption",
            },
            blocking=True,
        )
        mock_instance.send_video.assert_awaited_with(
            "12345",
            "http://vid.mp4",
            "Caption",
            quoted_message_id=None,
            expiration=None,
            seconds=None,
        )

        # 15. Test send_audio
        await hass.services.async_call(
            DOMAIN,
            "send_audio",
            {
                "target": "12345",
                "url": "http://audio.mp3",
                "ptt": True,
            },
            blocking=True,
        )
        mock_instance.send_audio.assert_awaited_with(
            "12345",
            "http://audio.mp3",
            True,
            quoted_message_id=None,
            expiration=None,
            seconds=None,
        )

        # 16. Test get_contacts
        await hass.services.async_call(
            DOMAIN,
            "get_contacts",
            {},
            blocking=True,
        )
        mock_instance.get_contacts.assert_awaited_once()

        # 17. Test check_number
        await hass.services.async_call(
            DOMAIN,
            "check_number",
            {"number": "12345"},
            blocking=True,
        )
        mock_instance.check_number.assert_awaited_with("12345")

        # 18. Test clear_chat
        await hass.services.async_call(
            DOMAIN,
            "clear_chat",
            {"target": "+49 (0)151 12345678"},
            blocking=True,
        )
        mock_instance.clear_chat.assert_awaited_with("+49 (0)151 12345678")

        # 19. Test delete_chat
        await hass.services.async_call(
            DOMAIN,
            "delete_chat",
            {"target": "12345-6789"},
            blocking=True,
        )
        mock_instance.delete_chat.assert_awaited_with("12345-6789")


async def test_send_message_multiple_targets(hass: HomeAssistant) -> None:
    """Test sending message to multiple targets (list and comma-separated)."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_URL: "http://localhost:8066", CONF_API_KEY: "mock"},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.whatsapp.WhatsAppApiClient") as mock_client_cls:
        mock_instance = mock_client_cls.return_value
        mock_instance.connect = AsyncMock(return_value=True)
        mock_instance.start_polling = AsyncMock()
        mock_instance.get_stats = AsyncMock(return_value={"connected": True})
        mock_instance.get_status = AsyncMock(return_value={"connected": True})
        mock_instance.get_dashboard = AsyncMock(return_value={})
        mock_instance.get_health = AsyncMock(return_value={"status": "connected"})
        mock_instance.send_message = AsyncMock(
            side_effect=["msg_1", "msg_2", "msg_3", "msg_4"]
        )

        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        hass.data[DOMAIN][entry.entry_id]["client"] = mock_instance

        # Test list of targets
        res = await hass.services.async_call(
            DOMAIN,
            "send_message",
            {"target": ["49111", "49222"], "message": "Broadcast text"},
            blocking=True,
            return_response=True,
        )
        assert res is not None
        assert res["success"] is True
        assert res["message_id"] == "msg_1"
        assert res["message_ids"] == ["msg_1", "msg_2"]
        assert mock_instance.send_message.call_count == 2

        # Test comma-separated string of targets
        res2 = await hass.services.async_call(
            DOMAIN,
            "send_message",
            {"target": "49333, 49444", "message": "Comma broadcast"},
            blocking=True,
            return_response=True,
        )
        assert res2 is not None
        assert res2["success"] is True
        assert res2["message_id"] == "msg_3"
        assert res2["message_ids"] == ["msg_3", "msg_4"]
        assert mock_instance.send_message.call_count == 4
