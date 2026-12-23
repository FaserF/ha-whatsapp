"""Shared async message sending helper for WhatsApp notify platform."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .api import WhatsAppApiClient

_LOGGER = logging.getLogger(__name__)


async def async_send_whatsapp_message(
    client: WhatsAppApiClient,
    recipient: str,
    message: str,
    data: dict[str, Any],
) -> None:
    """Helper function to dispatch different message types via the API client.

    This shared logic is extracted here so that both the NotifyEntity and
    the legacy NotificationService can use it without coupling to each other.
    """
    # Common parameters for all message types
    quoted = data.get("quote") or data.get("reply_to")
    expiration = data.get("expiration")

    if "poll" in data:
        # Send poll: data: { poll: { question: "...", options: [...] } }
        poll_data: dict[str, Any] = data["poll"]
        question = poll_data.get("question", message)
        options = poll_data.get("options", [])
        allow_multiple_responses = poll_data.get("allow_multiple_responses", False)
        await client.send_poll(
            recipient,
            question,
            options,
            quoted_message_id=quoted,
            expiration=expiration,
            allow_multiple_responses=allow_multiple_responses,
        )

    elif "location" in data:
        # Send location: data: { location: { lat, lon, name, address } }
        loc: dict[str, Any] = data["location"]
        lat = loc.get("latitude")
        lon = loc.get("longitude")
        if lat is None or lon is None:
            _LOGGER.error("Skipping location message: latitude/longitude missing")
            raise HomeAssistantError(
                "Skipping location message: latitude/longitude missing"
            )
        try:
            lat_f = float(lat)
            lon_f = float(lon)
        except (ValueError, TypeError) as err:
            _LOGGER.error(
                "Skipping location message: invalid coordinates: %s",
                err,
            )
            raise HomeAssistantError(
                "Skipping location message: invalid coordinates"
            ) from err

        await client.send_location(
            recipient,
            lat_f,
            lon_f,
            loc.get("name"),
            loc.get("address"),
            quoted_message_id=quoted,
            expiration=expiration,
        )
    elif "reaction" in data:
        # Send reaction: data: { reaction: "...", message_id: "..." }
        react = data["reaction"]
        if not isinstance(react, (str, dict)):
            raise HomeAssistantError(
                f"Invalid reaction payload type '{type(react).__name__}'; "
                "expected str or dict"
            )
        reaction = react if isinstance(react, str) else react.get("reaction")
        msg_id = (
            react.get("message_id")
            if isinstance(react, dict)
            else data.get("message_id")
        )
        if not reaction:
            raise HomeAssistantError(
                "Reaction message failed: missing 'reaction' field"
            )
        if not msg_id:
            raise HomeAssistantError(
                "Reaction message failed: missing 'message_id' field"
            )

        await client.send_reaction(recipient, reaction, msg_id)
    elif "image" in data:
        # Send image: data: { image: "..." }
        image_url = data["image"]
        await client.send_image(
            recipient,
            image_url,
            message,
            quoted_message_id=quoted,
            expiration=expiration,
        )
    elif "buttons" in data or "inline_keyboard" in data:
        # Send buttons: data: { buttons: [...], footer: "..." }
        # OR Telegram-style:
        # data: { inline_keyboard: [[{text: "...", callback_data: "..."}]] }
        buttons: list[dict[str, str]] | None = data.get("buttons")
        if not buttons and "inline_keyboard" in data:
            # Map Telegram-style to WhatsApp style
            buttons = []
            for row in data["inline_keyboard"]:
                for btn in row:
                    buttons.append(
                        {
                            "id": btn.get("callback_data", btn.get("url", "")),
                            "displayText": btn.get("text", ""),
                        }
                    )
        footer = data.get("footer")
        if buttons:
            await client.send_buttons(
                recipient,
                message,
                buttons,
                footer,
                quoted_message_id=quoted,
                expiration=expiration,
            )
        else:
            _LOGGER.warning(
                "Skipping buttons message to %s: empty buttons list "
                "(original data: %s)",
                recipient,
                data,
            )
            return
    elif "document" in data:
        # Send document: data: { document: "http://..." }
        url = data["document"]
        file_name = data.get("file_name")
        await client.send_document(
            recipient,
            url,
            file_name,
            message,
            quoted_message_id=quoted,
            expiration=expiration,
        )
    elif "video" in data:
        # Send video: data: { video: "http://..." }
        url = data["video"]
        await client.send_video(
            recipient, url, message, quoted_message_id=quoted, expiration=expiration
        )
    elif "audio" in data:
        # Send audio: data: { audio: "http://..." }
        url = data["audio"]
        ptt = data.get("ptt", False)
        await client.send_audio(
            recipient, url, ptt, quoted_message_id=quoted, expiration=expiration
        )
    elif "attachment" in data or "attachments" in data:
        # Handles single or multiple attachments:
        # data: {"attachment": "url_or_path"} or {"attachment": {"url": "..."}}
        # data: {"attachments": ["url1", "url2"]}
        raw_attachments = data.get("attachments") or data.get("attachment")
        if isinstance(raw_attachments, (str, dict)):
            attachments = [raw_attachments]
        elif isinstance(raw_attachments, list):
            attachments = list(raw_attachments)
        else:
            attachments = []

        for idx, att in enumerate(attachments):
            url_val = att.get("url") if isinstance(att, dict) else att
            if not url_val:
                continue
            url = str(url_val)
            caption = message if idx == 0 else None
            lower_url = url.lower().split("?")[0]
            if lower_url.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
                await client.send_image(
                    recipient,
                    url,
                    caption,
                    quoted_message_id=quoted,
                    expiration=expiration,
                )
            elif lower_url.endswith((".mp4", ".mov", ".avi", ".mkv", ".webm")):
                await client.send_video(
                    recipient,
                    url,
                    caption,
                    quoted_message_id=quoted,
                    expiration=expiration,
                )
            elif lower_url.endswith((".mp3", ".ogg", ".wav", ".m4a", ".opus", ".aac")):
                await client.send_audio(
                    recipient,
                    url,
                    data.get("ptt", False),
                    quoted_message_id=quoted,
                    expiration=expiration,
                )
            else:
                file_name = (
                    att.get("file_name") if isinstance(att, dict) else None
                ) or data.get("file_name")
                await client.send_document(
                    recipient,
                    url,
                    file_name,
                    caption,
                    quoted_message_id=quoted,
                    expiration=expiration,
                )
    else:
        # Default text message
        await client.send_message(
            recipient, message, quoted_message_id=quoted, expiration=expiration
        )
