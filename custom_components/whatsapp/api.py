"""HTTP client for the HA WhatsApp addon REST API.

This module provides :class:`WhatsAppApiClient`, an ``aiohttp``-based client
that communicates with the WhatsApp addon over its HTTP REST API.  Every
public method maps to one (or more) addon endpoints and follows the same
pattern:

1. Validate whether the target is on the whitelist.
2. Normalise the target to a valid WhatsApp JID via :meth:`ensure_jid`.
3. Delegate to a private ``*_internal`` helper that performs the actual
   HTTP request.
4. Retry on transient failures via :meth:`_send_with_retry`.

The client also manages an event-polling loop that calls a registered
callback whenever new messages arrive from the addon.

Example usage::

    client = WhatsAppApiClient(host="http://localhost:8066", api_key="secret")
    await client.start_polling(interval=5)
    await client.send_message("491234567890", "Hello from HA!")
    await client.close()
"""

import asyncio
import logging
from collections import deque
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


from .api_buttons import ApiButtonsMixin  # noqa: E402
from .api_chats import ApiChatsMixin  # noqa: E402
from .api_core import ApiCoreMixin  # noqa: E402
from .api_errors import WhatsAppAuthError, WhatsAppRateLimitError  # noqa: E402
from .api_group_admin import ApiGroupAdminMixin  # noqa: E402
from .api_groups import ApiGroupsMixin  # noqa: E402
from .api_interactive import ApiInteractiveMixin  # noqa: E402
from .api_media import ApiMediaMixin  # noqa: E402
from .api_messaging import ApiMessagingMixin  # noqa: E402
from .api_session import ApiSessionMixin  # noqa: E402
from .api_status import ApiStatusMixin  # noqa: E402


class WhatsAppApiClient(  # noqa: PLR0904 – many public API methods are intentional
    ApiCoreMixin,
    ApiSessionMixin,
    ApiStatusMixin,
    ApiMessagingMixin,
    ApiMediaMixin,
    ApiInteractiveMixin,
    ApiButtonsMixin,
    ApiGroupsMixin,
    ApiGroupAdminMixin,
    ApiChatsMixin,
):
    """Async HTTP client for the HA WhatsApp addon.

    This client wraps every HTTP endpoint exposed by the WhatsApp addon
    and provides a Pythonic interface for Home Assistant integrations.

    Attributes:
        host (str): Base URL of the addon, e.g. ``http://localhost:8066``.
        api_key (str | None): Optional API key sent in the
            ``X-Auth-Token`` header.
        session_id (str): Identifier of the WhatsApp session managed by the
            addon.  Defaults to ``"default"``.
        mask_sensitive_data (bool): When ``True``, phone numbers and message
            contents are partially masked in log output.
        whitelist (list[str]): Phone numbers / JIDs that are allowed to
            receive messages.  An empty list disables filtering.
        retry_attempts (int): Number of *extra* attempts after the first
            failure (0 = no retry).
        stats (dict[str, Any]): Running statistics updated after every
            send/receive operation.  Keys: ``sent``, ``received``,
            ``failed``, ``last_sent_message``, ``last_sent_target``,
            ``last_failed_message``, ``last_failed_target``,
            ``last_error_reason``, ``uptime``, ``version``, ``my_number``.
    """

    def __init__(
        self,
        host: str,
        api_key: str | None = None,
        session_id: str = "default",
        mask_sensitive_data: bool = False,
        whitelist: list[str] | None = None,
        recipient_aliases: dict[str, str] | None = None,
        config_url: str | None = None,
        ha_base_url: str | None = None,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        """Initialize the API client."""
        self.host = host.rstrip("/")
        self.config_url = config_url.rstrip("/") if config_url else self.host
        self.ha_base_url = ha_base_url
        self.api_key = api_key.strip() if api_key else None
        self.session_id = session_id
        self.mask_sensitive_data = mask_sensitive_data
        self.whitelist = whitelist or []
        self.recipient_aliases = recipient_aliases or {}
        self.retry_attempts = 2
        self.buttons_as_polls = False
        self._active_button_polls: dict[str, dict[str, Any]] = {}
        self._connected = False
        self._disconnect_reason: str | None = None
        self.stats: dict[str, Any] = {
            "sent": 0,
            "received": 0,
            "failed": 0,
            "last_sent_message": None,
            "last_sent_target": None,
            "last_failed_message": None,
            "last_failed_target": None,
            "last_error_reason": None,
            "uptime": 0,
            "version": None,
            "my_number": None,
        }
        self._callback: Any = None
        self._polling_enabled: bool = False
        self._polling_task: asyncio.Task[Any] | None = None  # type: ignore[assignment]
        self._last_poll_successful_time: float = 0.0
        self._last_poll_attempt_time: float = 0.0
        self._poll_degraded_logged: bool = False
        self._session: aiohttp.ClientSession | None = session  # type: ignore[assignment]
        self._owns_session: bool = session is None
        # Tracks IDs of messages sent by this HA integration so echoes can be
        # identified and blocked from firing whatsapp_message_received (loop guard).
        self._sent_message_ids: deque[str] = deque(maxlen=500)


__all__ = [
    "WhatsAppApiClient",
    "WhatsAppAuthError",
    "WhatsAppRateLimitError",
]
