# mypy: disable-error-code="attr-defined,no-any-return,arg-type,assignment,misc"
"""Cohesive mixin slice of WhatsAppApiClient."""

from __future__ import annotations

import logging
from typing import Any, cast

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .api_errors import WhatsAppAuthError

_LOGGER = logging.getLogger(__name__)


_UNSUPPORTED_INTERACTIVE_MARKERS = (
    "deprecated",
    "not supported",
    "unsupported",
    "not implemented",
    "missing parameters",
    "failed to send buttons",
    "failed to send list",
    "400",
    "404",
    "422",
    "501",
)


def _is_interactive_unsupported_error(err: Exception) -> bool:
    """Return True if an error indicates interactive buttons/lists are unsupported."""
    if isinstance(err, WhatsAppAuthError):
        return False
    msg = str(err).lower()
    return any(marker in msg for marker in _UNSUPPORTED_INTERACTIVE_MARKERS)


def _format_buttons_fallback_text(
    text: str,
    buttons: list[dict[str, str]],
    footer: str | None = None,
) -> str:
    """Render interactive buttons as a clean plain-text fallback message."""
    lines = [text.strip(), ""]
    for i, btn in enumerate(buttons, start=1):
        label = str(
            btn.get("text") or btn.get("displayText") or btn.get("id") or f"Option {i}"
        ).strip()
        lines.append(f"{i}. {label}")
    if footer:
        lines.extend(["", str(footer).strip()])
    return "\n".join(lines).strip()


def _format_list_fallback_text(
    title: str,
    text: str,
    button_text: str,
    sections: list[dict[str, Any]],
) -> str:
    """Render an interactive list menu as a clean plain-text fallback message."""
    lines: list[str] = []
    if title.strip():
        lines.append(f"*{title.strip()}*")
    if text.strip():
        lines.append(text.strip())
    for sec in sections or []:
        sec_title = str(sec.get("title") or "").strip()
        if sec_title:
            lines.extend(["", f"*{sec_title}*"])
        for row in sec.get("rows") or []:
            row_title = str(
                row.get("title") or row.get("id") or row.get("rowId") or ""
            ).strip()
            row_desc = str(row.get("description") or "").strip()
            if row_title:
                lines.append(f"- {row_title}" + (f": {row_desc}" if row_desc else ""))
    if not lines and button_text.strip():
        lines.append(button_text.strip())
    return "\n".join(lines).strip()


class ApiInteractiveMixin:
    """Methods `_send_list_internal` .. `get_groups` for WhatsAppApiClient."""

    async def _send_list_internal(
        self,
        number: str,
        title: str,
        text: str,
        button_text: str,
        sections: list[dict[str, Any]],
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send list logic."""
        api_url = f"{self.host}/send_list"
        payload: dict[str, Any] = {
            "number": number,
            "title": title,
            "text": text,
            "buttonText": button_text,
            "button_text": button_text,
            "sections": sections,
        }
        if quoted_message_id:
            payload["quotedMessageId"] = quoted_message_id
        if expiration:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                resp_text = await resp.text()
                error_msg = self._extract_error(resp_text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"List: {title}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send list: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"List: {title}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def send_contact(
        self,
        number: str,
        contact_name: str,
        contact_number: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a contact card (VCard)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        return cast(
            str,
            await self._send_with_retry(
                self._send_contact_internal,
                target_jid,
                contact_name,
                contact_number,
                quoted_message_id,
                expiration,
            ),
        )

    async def _send_contact_internal(
        self,
        number: str,
        contact_name: str,
        contact_number: str,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send contact logic."""
        api_url = f"{self.host}/send_contact"
        payload: dict[str, Any] = {
            "number": number,
            "contactName": contact_name,
            "contactNumber": contact_number,
        }
        if quoted_message_id:
            payload["quotedMessageId"] = quoted_message_id
        if expiration:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}

        async with (
            aiohttp.ClientSession() as session,
            session.post(
                api_url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError("Invalid API Key")
            if resp.status != 200:
                resp_text = await resp.text()
                error_msg = self._extract_error(resp_text)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Contact: {contact_name}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send contact: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Contact: {contact_name}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def set_presence(self, number: str, presence: str) -> None:
        """Set presence (available, composing, recording, paused)."""
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")
        url = f"{self.host}/set_presence"
        payload = {"number": target_jid, "presence": presence}
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise HomeAssistantError("Invalid API Key")
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                raise HomeAssistantError(f"Failed to set presence: {error_msg}")

    async def send_buttons(
        self,
        number: str,
        text: str,
        buttons: list[dict[str, str]],
        footer: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Send a message with buttons (with retry)."""
        if not text:
            raise HomeAssistantError("Message text cannot be empty for send_buttons.")
        if not buttons:
            raise HomeAssistantError("Buttons list cannot be empty for send_buttons.")
        for i, b in enumerate(buttons):
            if (
                not isinstance(b, dict)
                or not (b.get("id") or b.get("buttonId"))
                or not (b.get("text") or b.get("displayText"))
            ):
                raise HomeAssistantError(
                    f"Invalid button at index {i}: each button must have an "
                    "'id' (or 'buttonId') and 'text' (or 'displayText')."
                )
        if not self.is_allowed(number):
            raise HomeAssistantError(f"Target {number} is not in the whitelist.")
        target_jid = self.ensure_jid(number)
        if not target_jid:
            raise HomeAssistantError(f"Could not parse valid JID from target: {number}")

        if self.buttons_as_polls:
            seen_counts: dict[str, int] = {}
            poll_options: list[str] = []
            button_id_map: dict[str, str] = {}

            for i, b in enumerate(buttons):
                btn_id = str(b.get("id") or b.get("buttonId") or f"btn_{i}")
                raw_text = str(
                    b.get("text") or b.get("displayText") or f"Option {i + 1}"
                ).strip()
                if not raw_text:
                    raw_text = f"Option {i + 1}"

                if raw_text in seen_counts:
                    seen_counts[raw_text] += 1
                    unique_text = f"{raw_text} ({seen_counts[raw_text]})"
                else:
                    seen_counts[raw_text] = 1
                    unique_text = raw_text

                poll_options.append(unique_text)
                button_id_map[unique_text] = btn_id

            # WhatsApp requires at least 2 options for polls.
            # If only 1 button was provided, append a placeholder option
            # as an auto-fix for WhatsApp limitations.
            if len(poll_options) == 1:
                lang = getattr(self, "language", None) or "en"
                placeholder_label = (
                    "— (Platzhalter / WA-Limit) —"
                    if str(lang).lower().startswith("de")
                    else "— (Placeholder / WA Limit) —"
                )
                poll_options.append(placeholder_label)
                button_id_map[placeholder_label] = "__placeholder_ignore__"

            poll_question = f"{text}\n\n_{footer}_" if footer else text
            _LOGGER.debug(
                "Emulating buttons via WhatsApp Poll (buttons_as_polls=True): "
                "'%s' -> %s",
                poll_question,
                poll_options,
            )
            msg_id = await self.send_poll(
                number=target_jid,
                question=poll_question,
                options=poll_options,
                quoted_message_id=quoted_message_id,
                expiration=expiration,
                allow_multiple_responses=False,
            )
            if msg_id:
                self._active_button_polls[msg_id] = {
                    "question": poll_question,
                    "button_map": button_id_map,
                    "target": target_jid,
                }
                # Keep active_button_polls map bounded
                if len(self._active_button_polls) > 200:
                    oldest_key = next(iter(self._active_button_polls))
                    self._active_button_polls.pop(oldest_key, None)
            return msg_id

        _LOGGER.warning(
            "WhatsApp has deprecated interactive buttons on standard Multi-Device "
            "(Web) accounts. The message will be dispatched with graceful text "
            "fallback if unsupported. For reliable 1-click interactions, enable "
            "'Emulate buttons using Polls' or use 'whatsapp.send_poll'."
        )
        try:
            return cast(
                str,
                await self._send_with_retry(
                    self._send_buttons_internal,
                    target_jid,
                    text,
                    buttons,
                    footer,
                    quoted_message_id,
                    expiration,
                ),
            )
        except HomeAssistantError as err:
            if not _is_interactive_unsupported_error(err):
                raise
            _LOGGER.warning(
                "Interactive buttons unsupported by gateway (%s); falling back to plain text.",
                err,
            )
            fallback_text = _format_buttons_fallback_text(text, buttons, footer)
            return cast(
                str,
                await self.send_message(
                    target_jid,
                    fallback_text,
                    quoted_message_id=quoted_message_id,
                    expiration=expiration,
                ),
            )

    async def _send_buttons_internal(
        self,
        number: str,
        text: str,
        buttons: list[dict[str, str]],
        footer: str | None = None,
        quoted_message_id: str | None = None,
        expiration: int | None = None,
    ) -> str:
        """Internal send buttons logic."""
        url = f"{self.host}/send_buttons"
        formatted_buttons = [
            {
                "id": b.get("id") or b.get("buttonId") or f"btn_{i}",
                "buttonId": b.get("buttonId") or b.get("id") or f"btn_{i}",
                "text": b.get("text") or b.get("displayText") or "",
                "displayText": b.get("displayText") or b.get("text") or "",
            }
            for i, b in enumerate(buttons)
        ]
        payload: dict[str, Any] = {
            "number": number,
            "text": text,
            "message": text,
            "buttons": formatted_buttons,
            "footer": footer,
        }
        if quoted_message_id is not None:
            payload["quotedMessageId"] = quoted_message_id
        if expiration is not None:
            payload["expiration"] = expiration
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with (
            aiohttp.ClientSession() as session,
            session.post(
                url,
                json=payload,
                headers=headers,
                params={"session_id": self.session_id},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp,
        ):
            if resp.status == 401:
                raise WhatsAppAuthError(
                    "Invalid API Key. Please check your configuration."
                )
            if resp.status != 200:
                text_content = await resp.text()
                error_msg = self._extract_error(text_content)
                self.stats["failed"] += 1
                self.stats["last_failed_message"] = f"Buttons: {text}"
                self.stats["last_failed_target"] = number
                self.stats["last_error_reason"] = error_msg
                raise HomeAssistantError(f"Failed to send buttons: {error_msg}")

            result = await resp.json()
            msg_id = str(result.get("id", ""))
            self.stats["sent"] += 1
            self.stats["last_sent_message"] = f"Buttons: {text}"
            self.stats["last_sent_target"] = number
            return msg_id

        return ""

    async def get_groups(self) -> list[dict[str, Any]]:
        """Fetch all participating groups."""
        url = f"{self.host}/groups"
        headers = {"X-Auth-Token": self.api_key} if self.api_key else {}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(
                    url,
                    headers=headers,
                    params={"session_id": self.session_id},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 401:
                        raise HomeAssistantError("Invalid API Key")
                    if resp.status == 429:
                        data = await resp.json()
                        detail = data.get("detail", "Rate limited")
                        remaining = data.get("cooldown_remaining", "unknown")
                        raise HomeAssistantError(f"{detail} (Remaining: {remaining}s)")
                    if resp.status == 200:
                        data = await resp.json()
                        return list(data)
                    raise HomeAssistantError(f"Addon error {resp.status}")
            except HomeAssistantError:
                raise
            except Exception as e:
                _LOGGER.error("Error fetching groups from addon: %s", e)
                return []
