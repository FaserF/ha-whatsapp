"""Incoming message and event callback handler for HA WhatsApp."""

from __future__ import annotations

import time
from logging import getLogger
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import WhatsAppApiClient
from .const import (
    CONF_MARK_AS_READ,
    CONF_SELF_MESSAGES,
    EVENT_MESSAGE_RECEIVED,
    EVENT_MESSAGE_SENT,
)
from .coordinator import WhatsAppDataUpdateCoordinator

_LOGGER = getLogger(__name__)


def make_incoming_message_handler(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: WhatsAppApiClient,
    coordinator: WhatsAppDataUpdateCoordinator,
    session_id: str,
    whitelist: list[Any] | None,
) -> Any:
    """Create the incoming event callback bound to a config entry."""

    def handle_incoming_message(data: dict[str, Any]) -> None:
        """Handle incoming message or event from API."""
        if not isinstance(data, dict):
            _LOGGER.debug("Skipping non-dict incoming event payload: %s", data)
            return

        event_type = str(data.get("type", "")).lower()
        if event_type in (
            "config_updated",
            "state_changed",
            "moderation_updated",
            "telegram_updated",
        ):
            _LOGGER.debug(
                "Received config update event (%s) from addon, refreshing coordinator",
                event_type,
            )
            hass.async_create_task(coordinator.async_request_refresh())
            return

        # Normalize sender for the event
        # The addon now sends 'sender_number' which is the best-effort phone number
        # We prefer that over splitting the raw JID which might be an LID (UUID)
        full_sender = data.get("sender", "")
        sender_number = data.get("sender_number")

        # The 'sender' field should be the full JID for direct use in replies/services
        data["sender"] = full_sender
        data["raw_sender"] = full_sender

        if sender_number:
            clean_sender = sender_number
        else:
            # Fallback for older addon versions or weird cases
            clean_sender = full_sender
            if "@s.whatsapp.net" in full_sender or "@lid" in full_sender:
                clean_sender = full_sender.split("@")[0]

        data["sender_number"] = clean_sender
        data["person_number"] = clean_sender

        # Self-message handling (fromMe)
        raw_msg = data.get("raw", {})
        from_me = bool(
            raw_msg.get("key", {}).get("fromMe", False) or data.get("from_me", False)
        )
        remote_id = str(
            raw_msg.get("key", {}).get("remoteJid", "")
            or data.get("to")
            or data.get("from", "")
        )
        is_group = "@g.us" in remote_id or bool(data.get("is_group", False))

        # Determine message identity
        incoming_msg_id = str(
            raw_msg.get("key", {}).get("id", "")
            or data.get("id", "")
            or data.get("message_id", "")
        )
        is_ha_echo = client.was_sent_by_ha(incoming_msg_id)

        if from_me:
            # Determine sender number for sent message (my own number / account number)
            my_number = client.stats.get("my_number") or ""
            my_sender_number = (
                my_number.split("@")[0].split(":")[0] if my_number else "me"
            )
            # Determine recipient number (prefer sender_number if provided by gateway, otherwise extract digits)
            raw_sender_number = data.get("sender_number")
            if (
                raw_sender_number
                and not str(raw_sender_number).startswith("1576")
                and "@lid" not in str(raw_sender_number)
            ):
                recipient_num = str(raw_sender_number)
            elif "@s.whatsapp.net" in remote_id:
                recipient_num = remote_id.split("@")[0].split(":")[0]
            elif "@lid" in remote_id:
                recipient_num = (
                    data.get("sender_number") or remote_id.split("@")[0].split(":")[0]
                )
            elif "@g.us" in remote_id:
                recipient_num = remote_id.split("@")[0].split(":")[0]
            else:
                recipient_num = remote_id

            # Fire dedicated whatsapp_message_sent event with rich metadata (Issue #94)
            sent_data = {
                **data,
                "from": "me",
                "to": remote_id,
                "sender": "me",
                "sender_number": my_sender_number,
                "recipient": remote_id,
                "recipient_number": recipient_num,
                "is_group": is_group,
                "entry_id": entry.entry_id,
                "session_id": session_id,
                "from_me": True,
            }
            if is_group:
                sent_data["group_id"] = remote_id

            _LOGGER.debug("Firing WhatsApp sent event: %s", sent_data)
            hass.bus.async_fire(EVENT_MESSAGE_SENT, sent_data)

            # Sync coordinator stats in real time so sent entity reflects state change immediately
            client_stats = getattr(client, "stats", None)
            if (
                isinstance(client_stats, dict)
                and coordinator.data
                and isinstance(coordinator.data, dict)
            ):
                updated_data = dict(coordinator.data)
                updated_stats = dict(updated_data.get("stats", {}))
                updated_stats.update(client_stats)
                updated_data["stats"] = updated_stats
                coordinator.async_set_updated_data(updated_data)

            # --- Loop Guard (highest priority for received events) ---
            # If the message ID was sent by HA itself, drop it from received events
            # to prevent infinite feedback loops in automations.
            if is_ha_echo:
                _LOGGER.debug(
                    "Dropping echo of HA-sent message %s from received events — "
                    "loop guard (ID match)",
                    incoming_msg_id,
                )
                return

            # Unless explicitly enabled in options, don't also fire received event
            if not entry.options.get(CONF_SELF_MESSAGES, False):
                _LOGGER.debug(
                    "Ignoring self-message from whatsapp_message_received (fromMe) "
                    "as self_messages option is disabled"
                )
                return

            # When self_messages is enabled, ensure the received event's sender fields
            # reflect 'me' (own account) rather than the recipient's phone number
            data["from"] = "me"
            data["sender"] = "me"
            data["sender_number"] = my_sender_number
            data["person_number"] = my_sender_number
            data["recipient"] = remote_id
            data["recipient_number"] = recipient_num

        # If incoming non-fromMe message was somehow flagged as sent by HA, drop it
        if is_ha_echo:
            _LOGGER.debug(
                "Dropping echo of HA-sent message %s — loop guard (ID match)",
                incoming_msg_id,
            )
            return

        # Whitelist filtering
        if whitelist is not None:
            # For groups, the raw data contains the group JID in remoteJid
            remote_id = raw_msg.get("key", {}).get("remoteJid", "")
            is_group = "@g.us" in remote_id
            target = remote_id if is_group else full_sender

            if not client.is_allowed(target):
                _LOGGER.debug(
                    "Ignoring incoming message from non-whitelisted %s: %s",
                    "group" if is_group else "sender",
                    client.mask(target),
                )
                return

        # Add session identifiers to let users distinguish between multiple bots
        data["entry_id"] = entry.entry_id
        data["session_id"] = session_id

        _LOGGER.debug("Firing WhatsApp event: %s", data)
        hass.bus.async_fire(EVENT_MESSAGE_RECEIVED, data)

        # Update client statistics in real time so received sensor and Activity Log update immediately
        client_stats = getattr(client, "stats", None)
        if isinstance(client_stats, dict):
            client_stats["received"] = (client_stats.get("received") or 0) + 1
            if (
                "lifetime_received" in client_stats
                and client_stats["lifetime_received"] is not None
            ):
                client_stats["lifetime_received"] = (
                    int(client_stats["lifetime_received"]) + 1
                )
            msg_text = data.get("text") or data.get("message") or ""
            sender_val = data.get("sender_number") or data.get("sender") or ""
            client_stats["last_received_message"] = msg_text
            client_stats["last_received_sender"] = sender_val
            client_stats["last_received_time"] = int(time.time() * 1000)

            # Notify coordinator listeners immediately so entities reflect the new state in real time
            if coordinator.data and isinstance(coordinator.data, dict):
                updated_data = dict(coordinator.data)
                updated_stats = dict(updated_data.get("stats", {}))
                updated_stats.update(client_stats)
                updated_data["stats"] = updated_stats
                coordinator.async_set_updated_data(updated_data)
            else:
                hass.async_create_task(coordinator.async_request_refresh())

        # Check for interactive button / template response
        raw_msg_msg = raw_msg.get("message", {})
        button_id = None
        if "buttonsResponseMessage" in raw_msg_msg:
            button_id = raw_msg_msg["buttonsResponseMessage"].get("selectedButtonId")
        elif "listResponseMessage" in raw_msg_msg:
            reply = raw_msg_msg["listResponseMessage"].get("singleSelectReply", {})
            button_id = reply.get("selectedRowId")
        elif "templateButtonReplyMessage" in raw_msg_msg:
            button_id = raw_msg_msg["templateButtonReplyMessage"].get("selectedId")
        elif "pollUpdateMessage" in raw_msg_msg:
            # Check if this poll was created as a button emulation poll
            poll_creation_key = raw_msg_msg["pollUpdateMessage"].get(
                "pollCreationMessageKey", {}
            )
            poll_creation_id = poll_creation_key.get("id")
            if poll_creation_id and poll_creation_id in client._active_button_polls:
                poll_info = client._active_button_polls[poll_creation_id]
                button_map = poll_info.get("button_map", {})
                votes = data.get("vote", [])
                if isinstance(votes, list) and votes:
                    selected_text = votes[0]
                    button_id = button_map.get(selected_text)
                    if button_id and button_id != "__placeholder_ignore__":
                        _LOGGER.info(
                            "Resolved emulated button press from WhatsApp poll vote: "
                            "'%s' -> button_id '%s'",
                            selected_text,
                            button_id,
                        )
                    else:
                        button_id = None

        if button_id:
            button_data = {**data, "button_id": button_id}
            _LOGGER.debug("Firing WhatsApp button event: %s", button_data)
            hass.bus.async_fire("whatsapp_button_pressed", button_data)

        # Automatically mark as read if enabled
        if entry.options.get(CONF_MARK_AS_READ, False):
            # Extract ID and sender JID from the nested raw data
            # Try to get message_id from 'raw.key.id' or fallback to top-level 'id'
            message_id = raw_msg.get("key", {}).get("id") or data.get("id")
            number = data.get("sender")  # Full JID (e.g. 123456789@s.whatsapp.net)

            if message_id and number:

                async def _safe_mark_as_read(_number: str, _message_id: str) -> None:
                    """Call mark_as_read and swallow any exception to avoid

                    'Task exception was never retrieved' log spam when the addon
                    is under load or a request times out.
                    """
                    try:
                        await client.mark_as_read(_number, _message_id)
                    except Exception as _exc:  # noqa: BLE001
                        _LOGGER.warning(
                            "Auto-mark-as-read failed for %s (msg %s): %s",
                            client.mask(_number),
                            _message_id,
                            _exc,
                        )

                entry.async_create_background_task(
                    hass,
                    _safe_mark_as_read(number, message_id),
                    name="whatsapp_mark_as_read",
                )
            else:
                _LOGGER.warning(
                    "Auto-mark-as-read enabled but missing data. "
                    "Message ID: %s, Number: %s",
                    message_id,
                    number,
                )

    return handle_incoming_message
