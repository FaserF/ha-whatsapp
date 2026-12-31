"""Service target parsing and dispatch handlers for HA WhatsApp."""

from __future__ import annotations

from logging import getLogger
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError

from .api import WhatsAppApiClient
from .const import DOMAIN

_LOGGER = getLogger(__name__)


def make_service_dispatcher(
    hass: HomeAssistant, get_client_cb: Any, _handle_search_groups: Any
) -> Any:
    """Build and return the unified WhatsApp service call dispatcher."""

    def _parse_service_targets(raw_target: Any) -> list[str]:
        if not raw_target:
            return []
        if isinstance(raw_target, (list, tuple, set)):
            results: list[str] = []
            for item in raw_target:
                results.extend(_parse_service_targets(item))
            return results
        if isinstance(raw_target, str):
            return [s.strip() for s in raw_target.split(",") if s.strip()]
        return [str(raw_target).strip()]

    async def _dispatch_to_targets(
        targets: list[str],
        send_fn: Any,
        client: WhatsAppApiClient | None = None,
    ) -> dict[str, Any]:
        if not targets:
            raise HomeAssistantError("At least one target recipient is required.")
        msg_ids: list[str] = []
        errors: list[tuple[str, Exception]] = []
        for tgt in targets:
            try:
                mid = await send_fn(tgt)
                msg_ids.append(mid)
            except Exception as err:
                if len(targets) == 1:
                    raise
                errors.append((tgt, err))
        if errors and not msg_ids:
            raise HomeAssistantError(
                f"Failed to send to {len(errors)} recipient(s): {', '.join(f'{r}: {e}' for r, e in errors)}"
            )
        # Update coordinator entity states in real time
        if client:
            client_stats = getattr(client, "stats", None)
            if isinstance(client_stats, dict):
                for _eid, inst_data in hass.data.get(DOMAIN, {}).items():
                    if inst_data.get("client") is client and "coordinator" in inst_data:
                        coord = inst_data["coordinator"]
                        if coord.data and isinstance(coord.data, dict):
                            updated_data = dict(coord.data)
                            updated_stats = dict(updated_data.get("stats", {}))
                            updated_stats.update(client_stats)
                            updated_data["stats"] = updated_stats
                            coord.async_set_updated_data(updated_data)
                        break

        res: dict[str, Any] = {
            "success": True,
            "message_id": msg_ids[0] if msg_ids else None,
        }
        if len(targets) > 1:
            res["message_ids"] = msg_ids
            if errors:
                res["errors"] = [f"{r}: {e}" for r, e in errors]
        return res

    async def _handle_service(call: ServiceCall) -> Any:
        """General service handler for routing."""
        account = call.data.get("account")
        client = get_client_cb(hass, account)

        service = call.service
        data: dict[str, Any] = {k: v for k, v in call.data.items() if k != "account"}

        def _get_quoted() -> str | None:
            return data["quote"] if "quote" in data else data.get("reply_to")

        async def _dispatch(targets_list: list[str], send_func: Any) -> dict[str, Any]:
            return await _dispatch_to_targets(targets_list, send_func, client=client)

        if service in (
            "send_message",
            "send_poll",
            "send_image",
            "send_location",
            "send_event",
            "send_reaction",
            "send_document",
            "send_video",
            "send_audio",
            "send_list",
            "send_contact",
            "send_buttons",
        ):
            targets = _parse_service_targets(data.get("target"))

            if service == "send_message":
                return await _dispatch(
                    targets,
                    lambda t: client.send_message(
                        t,
                        data.get("message", ""),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                    ),
                )
            elif service == "send_poll":
                return await _dispatch(
                    targets,
                    lambda t: client.send_poll(
                        t,
                        data.get("question", ""),
                        data.get("options", []),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                        allow_multiple_responses=data.get(
                            "allow_multiple_responses", False
                        ),
                    ),
                )
            elif service == "send_image":
                return await _dispatch(
                    targets,
                    lambda t: client.send_image(
                        t,
                        data.get("url", ""),
                        data.get("caption"),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                    ),
                )
            elif service == "send_location":
                return await _dispatch(
                    targets,
                    lambda t: client.send_location(
                        t,
                        float(data.get("latitude", 0)),
                        float(data.get("longitude", 0)),
                        data.get("name"),
                        data.get("address"),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                    ),
                )
            elif service == "send_event":
                return await _dispatch(
                    targets,
                    lambda t: client.send_event(
                        t,
                        data.get("name", ""),
                        description=data.get("description"),
                        date=data.get("date"),
                        location=data.get("location"),
                        join_link=data.get("join_link"),
                        is_canceled=data.get("is_canceled", False),
                        expiration=data.get("expiration"),
                    ),
                )
            elif service == "send_reaction":
                return await _dispatch(
                    targets,
                    lambda t: client.send_reaction(
                        t,
                        data.get("reaction", ""),
                        data.get("message_id", ""),
                    ),
                )
            elif service == "send_document":
                return await _dispatch(
                    targets,
                    lambda t: client.send_document(
                        t,
                        data.get("url", ""),
                        data.get("file_name"),
                        data.get("message"),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                        mimetype=data.get("mimetype") or data.get("mime_type"),
                    ),
                )
            elif service == "send_video":
                return await _dispatch(
                    targets,
                    lambda t: client.send_video(
                        t,
                        data.get("url", ""),
                        data.get("message"),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                        seconds=data.get("seconds"),
                    ),
                )
            elif service == "send_audio":
                return await _dispatch(
                    targets,
                    lambda t: client.send_audio(
                        t,
                        data.get("url", ""),
                        data.get("ptt", False),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                        seconds=data.get("seconds"),
                    ),
                )
            elif service == "send_list":
                return await _dispatch(
                    targets,
                    lambda t: client.send_list(
                        t,
                        data.get("title") or "",
                        data.get("text") or "",
                        data.get("button_text") or "",
                        data.get("sections", []),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                    ),
                )
            elif service == "send_contact":
                return await _dispatch(
                    targets,
                    lambda t: client.send_contact(
                        t,
                        data.get("name", ""),
                        data.get("contact_number", ""),
                    ),
                )
            elif service == "send_buttons":
                return await _dispatch(
                    targets,
                    lambda t: client.send_buttons(
                        t,
                        data.get("message", ""),
                        data.get("buttons", []),
                        data.get("footer"),
                        quoted_message_id=_get_quoted(),
                        expiration=data.get("expiration"),
                    ),
                )
        elif service == "revoke_message":
            msg_id = await client.revoke_message(
                data.get("target", ""), data.get("message_id", "")
            )
            return {"success": True, "message_id": msg_id}
        elif service == "edit_message":
            msg_id = await client.edit_message(
                data.get("target", ""),
                data.get("message_id", ""),
                data.get("message", ""),
            )
            return {"success": True, "message_id": msg_id}

        elif service == "configure_webhook":
            await client.set_webhook(
                data.get("url", ""), data.get("enabled", True), data.get("token")
            )
            return {"success": True}
        elif service == "update_presence":
            await client.set_presence(data.get("target", ""), data.get("presence", ""))
            return {"success": True}

        elif service == "mark_as_read":
            await client.mark_as_read(data.get("target", ""), data.get("message_id"))
            return {"success": True}
        elif service == "search_groups":
            await _handle_search_groups(hass, client, data.get("name_filter", ""))
        elif service == "get_contacts":
            contacts = await client.get_contacts()
            return {"contacts": contacts}
        elif service == "check_number":
            return await client.check_number(data.get("number", ""))
        elif service == "create_group":
            return await client.create_group(
                data.get("subject") or data.get("name") or "",
                data.get("participants", []),
            )
        elif service == "add_group_participant":
            return await client.add_group_participants(
                data.get("target", ""), data.get("participants", [])
            )
        elif service == "remove_group_participant":
            return await client.remove_group_participants(
                data.get("target", ""), data.get("participants", [])
            )
        elif service == "promote_group_participant":
            return await client.promote_group_participants(
                data.get("target", ""), data.get("participants", [])
            )
        elif service == "demote_group_participant":
            return await client.demote_group_participants(
                data.get("target", ""), data.get("participants", [])
            )
        elif service == "leave_group":
            return await client.leave_group(data.get("target", ""))
        elif service == "update_group_subject":
            return await client.update_group_subject(
                data.get("target", ""), data.get("subject", "")
            )
        elif service == "update_group_description":
            return await client.update_group_description(
                data.get("target", ""), data.get("description", "")
            )
        elif service == "update_group_settings":
            return await client.update_group_settings(
                data.get("target", ""),
                announce=data.get("announce"),
                locked=data.get("locked"),
            )
        elif service == "join_group":
            return await client.join_group_via_invite(data.get("code", ""))
        elif service == "star_message":
            return await client.star_message(
                data.get("target", ""), data.get("message_id", ""), star=True
            )
        elif service == "unstar_message":
            return await client.unstar_message(
                data.get("target", ""), data.get("message_id", "")
            )
        elif service == "pin_message":
            return await client.pin_message(
                data.get("target", ""),
                data.get("message_id", ""),
                duration=data.get("duration", 86400),
            )
        elif service == "unpin_message":
            return await client.unpin_message(
                data.get("target", ""), data.get("message_id", "")
            )
        elif service == "forward_message":
            return await client.forward_message(
                data.get("target", ""),
                data.get("message_id", ""),
                data.get("destination", ""),
            )
        elif service == "send_status":
            return await client.send_status(
                message=data.get("message"),
                url=data.get("url"),
                caption=data.get("caption"),
            )
        elif service == "get_profile_picture":
            return {
                "profile_picture_url": await client.get_profile_picture(data["target"])
            }
        elif service == "get_contact_info":
            return await client.get_contact_about(data["target"])
        elif service == "block_contact":
            return await client.block_contact(data["target"])
        elif service == "unblock_contact":
            return await client.unblock_contact(data["target"])
        elif service == "archive_chat":
            return await client.archive_chat(data["target"])
        elif service == "unarchive_chat":
            return await client.unarchive_chat(data["target"])
        elif service == "mute_chat":
            return await client.mute_chat(
                data["target"], duration_ms=data.get("duration_ms", 8 * 3600 * 1000)
            )
        elif service == "unmute_chat":
            return await client.unmute_chat(data["target"])
        elif service == "get_channel_info":
            return await client.get_channel_info(
                data.get("target") or data.get("code") or ""
            )
        elif service == "follow_channel":
            return await client.follow_channel(data["target"])
        elif service == "unfollow_channel":
            return await client.unfollow_channel(data["target"])
        elif service == "mute_channel":
            return await client.mute_channel(data["target"])
        elif service == "unmute_channel":
            return await client.unmute_channel(data["target"])
        elif service == "add_chat_label":
            return await client.add_chat_label(data["target"], data["label_id"])
        elif service == "remove_chat_label":
            return await client.remove_chat_label(data["target"], data["label_id"])
        elif service == "mark_as_unread":
            return await client.mark_as_unread(data["target"])
        elif service == "clear_chat":
            return await client.clear_chat(data["target"])
        elif service == "delete_chat":
            return await client.delete_chat(data["target"])
        elif service == "get_chat_messages":
            return await client.get_chat_messages(
                data["target"], limit=data.get("limit", 50)
            )
        elif service == "enable_moderation":
            return await client.enable_group_moderation(data["target"])
        elif service == "disable_moderation":
            return await client.disable_group_moderation(data["target"])
        elif service == "warn_user":
            return await client.warn_user(
                data["target"], data["user_id"], data.get("reason")
            )
        elif service == "clear_warnings":
            return await client.clear_warnings(data["target"], data["user_id"])
        elif service == "import_moderation_config":
            return await client.import_moderation_config(
                data["target"], data.get("config", {})
            )
        elif service == "configure_telegram_bot":
            return await client.update_telegram_config(
                bot_token=data.get("bot_token"),
                enabled=data.get("enabled"),
            )
        elif service == "add_telegram_mapping":
            return await client.add_telegram_mapping(
                wa_jid=data["wa_jid"],
                tg_chat_id=data["tg_chat_id"],
                bot_id=data.get("bot_id"),
                mapping_name=data.get("mapping_name"),
                wa_name=data.get("wa_name"),
                tg_chat_title=data.get("tg_chat_title"),
                sync_mode=data.get("sync_mode", "bidirectional"),
                include_group_name=data.get("include_group_name", False),
                include_sender_name=data.get("include_sender_name", True),
                sync_self_messages=data.get("sync_self_messages", False),
                tg_thread_id=data.get("tg_thread_id"),
                convert_formatting=data.get("convert_formatting", True),
                anonymize_phone_numbers=data.get("anonymize_phone_numbers", False),
                ignore_command_prefixes=data.get("ignore_command_prefixes", ""),
                sync_reactions=data.get("sync_reactions", True),
                sync_edits=data.get("sync_edits", True),
                sync_deletions=data.get("sync_deletions", True),
                is_direct_chat_mirror=data.get("is_direct_chat_mirror", False),
            )
        elif service == "remove_telegram_mapping":
            return await client.delete_telegram_mapping(data["mapping_id"])
        elif service == "set_auto_responder":
            return await client.set_auto_responder_config(
                enabled=data.get("enabled"),
                start_time=data.get("start_time"),
                end_time=data.get("end_time"),
                direct_only=data.get("direct_only"),
                once_per_contact=data.get("once_per_contact"),
                message_template=data.get("message_template"),
            )
        elif service == "reset_auto_responder_seen":
            return await client.reset_auto_responder_seen()
        elif service == "get_group_participants":
            return await client.get_group_participants(data["group_jid"])
        return None

    return _handle_service
