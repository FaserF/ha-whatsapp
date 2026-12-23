import contextlib
from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

# Import ha_stubs to ensure it's available
import ha_stubs
import pytest


def pytest_sessionstart(session: Any) -> None:  # noqa: ARG001
    """Called after the Session object has been created and before performing collection and entering the run test loop."""  # noqa: E501
    import sys

    if sys.platform == "win32":
        import asyncio

        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        import aiodns

        _orig_dns_cancel = aiodns.DNSResolver.cancel

        def _safe_dns_cancel(self: Any) -> None:
            if hasattr(self, "_channel"):
                _orig_dns_cancel(self)

        aiodns.DNSResolver.cancel = _safe_dns_cancel
    except Exception:
        pass
    try:
        import pytest_socket

        # Intercept socket_allow_hosts so any downstream call
        # automatically retains ::1, 127.0.0.1, and localhost
        if hasattr(pytest_socket, "socket_allow_hosts") and not getattr(
            pytest_socket, "_patched_for_ipv6", False
        ):
            orig_allow_hosts = pytest_socket.socket_allow_hosts

            def _safe_socket_allow_hosts(*args: Any, **kwargs: Any) -> Any:
                allowed_hosts: list[str] = []
                if args and args[0] is not None:
                    allowed_hosts = list(args[0])
                elif "allowed" in kwargs and kwargs["allowed"] is not None:
                    allowed_hosts = list(kwargs["allowed"])
                elif "allowed_hosts" in kwargs and kwargs["allowed_hosts"] is not None:
                    allowed_hosts = list(kwargs["allowed_hosts"])

                for h in ("::1", "127.0.0.1", "localhost", "0.0.0.0", "::"):
                    if h not in allowed_hosts:
                        allowed_hosts.append(h)

                allow_unix = kwargs.get(
                    "allow_unix_socket",
                    args[1] if len(args) > 1 else True,
                )
                return orig_allow_hosts(allowed_hosts, allow_unix)

            pytest_socket.socket_allow_hosts = _safe_socket_allow_hosts
            pytest_socket._patched_for_ipv6 = True

        pytest_socket.socket_allow_hosts(
            ["::1", "127.0.0.1", "localhost", "0.0.0.0", "::"], allow_unix_socket=True
        )
        if hasattr(pytest_socket, "enable_socket"):
            pytest_socket.enable_socket()
        elif hasattr(pytest_socket, "enable_sockets"):
            pytest_socket.enable_sockets()

        orig_check = getattr(pytest_socket, "_check_address", None)
        if orig_check and not getattr(pytest_socket, "_check_address_patched", False):

            def _safe_check_address(address: Any) -> None:
                if isinstance(address, tuple) and address:
                    host = str(address[0])
                    if host in ("::1", "127.0.0.1", "localhost", "0.0.0.0", "::"):
                        return
                orig_check(address)

            pytest_socket._check_address = _safe_check_address
            pytest_socket._check_address_patched = True
    except Exception:
        pass
    ha_stubs._build_ha_stub_modules()


@pytest.fixture(autouse=True)
def _patch_aiodns_resolver() -> Generator[None]:
    """Patch aiodns.DNSResolver.__init__ on Windows to prevent error."""
    import sys
    from unittest.mock import patch

    if sys.platform == "win32":
        try:
            with patch("aiodns.DNSResolver.__init__", return_value=None):
                yield
        except (ImportError, ModuleNotFoundError):
            yield
    else:
        yield


def _ensure_sockets() -> None:
    import socket

    pytest_socket = None
    try:
        import pytest_socket

        if hasattr(pytest_socket, "socket_allow_hosts"):
            pytest_socket.socket_allow_hosts(
                ["::1", "127.0.0.1", "localhost", "0.0.0.0", "::"],
                allow_unix_socket=True,
            )
        if hasattr(pytest_socket, "enable_socket"):
            pytest_socket.enable_socket()
        elif hasattr(pytest_socket, "enable_sockets"):
            pytest_socket.enable_sockets()
        if hasattr(pytest_socket, "_true_socket"):
            socket.socket = pytest_socket._true_socket
    except Exception:
        pass

    # On Windows, socket.socketpair uses fallback sockets.
    # We patch socket.socketpair to temporarily use _true_socket if available.
    orig_socketpair = getattr(socket, "socketpair", None)
    if (
        orig_socketpair
        and not getattr(orig_socketpair, "_ha_wa_safe", False)
        and pytest_socket
        and hasattr(pytest_socket, "_true_socket")
    ):

        def _safe_socketpair(*args: Any, **kwargs: Any) -> Any:
            old_sock = socket.socket
            socket.socket = pytest_socket._true_socket
            try:
                return orig_socketpair(*args, **kwargs)
            finally:
                socket.socket = old_sock

        _safe_socketpair._ha_wa_safe = True  # type: ignore[attr-defined]
        socket.socketpair = _safe_socketpair


def pytest_runtest_setup(item: Any) -> None:  # noqa: ARG001
    """Hook running before each test item setup."""
    _ensure_sockets()


def pytest_runtest_teardown(item: Any) -> None:  # noqa: ARG001
    """Hook running after each test item execution."""
    _ensure_sockets()


@pytest.fixture(autouse=True)
def enable_socket() -> Generator[None]:
    """Enable socket access during custom component testing."""
    _ensure_sockets()
    yield
    _ensure_sockets()


@pytest.fixture(autouse=True)
def socket_enabled(
    socket_enabled: Any = None,  # noqa: ARG001
) -> Generator[None]:
    """Ensure socket_enabled fixture always includes IPv6 ::1 and localhost."""
    _ensure_sockets()
    yield
    _ensure_sockets()


@pytest.fixture(autouse=True)  # type: ignore[untyped-decorator]
def cleanup_whatsapp_module_cache() -> Generator[None]:
    """Clear sys.modules between tests to ensure fresh global variables."""
    import sys

    def _reset_globals() -> None:
        if "custom_components.whatsapp" in sys.modules:
            with contextlib.suppress(Exception):
                sys.modules["custom_components.whatsapp"]._SERVICES_REGISTERED = False

    _reset_globals()
    to_del = [m for m in sys.modules if m.startswith("custom_components.whatsapp")]
    for m in to_del:
        sys.modules.pop(m, None)
    yield
    _reset_globals()
    to_del = [m for m in sys.modules if m.startswith("custom_components.whatsapp")]
    for m in to_del:
        sys.modules.pop(m, None)


@pytest.fixture  # type: ignore[untyped-decorator]
def mock_client() -> MagicMock:
    """Fixture for mocking WhatsAppApiClient."""
    from custom_components.whatsapp.api import WhatsAppApiClient

    client = MagicMock(spec=WhatsAppApiClient)
    client.connect = AsyncMock(return_value=True)
    client.start_session = MagicMock(return_value=None)
    client.get_qr_code = AsyncMock(return_value="data:image/png;base64,mock_qr")
    client.get_stats = AsyncMock(
        return_value={
            "sent": 0,
            "failed": 0,
            "my_number": "123456789",
            "connected": True,
        }
    )
    client.register_callback = MagicMock()
    client.start_polling = AsyncMock()
    client.close = AsyncMock()
    client.mark_as_read = MagicMock(return_value=None)
    client.get_dashboard = AsyncMock(return_value={})
    client.get_status = AsyncMock(return_value={"connected": True})
    client.get_chats = AsyncMock(return_value={"total_chats": 0, "groups": []})
    client.get_health = AsyncMock(return_value={"status": "connected"})
    client.stats = {"sent": 0, "failed": 0, "my_number": "123456789", "connected": True}
    return client


@pytest.fixture  # type: ignore[untyped-decorator]
def hass(mock_client: MagicMock) -> MagicMock:
    """Fixture to mock Home Assistant object."""
    from conftest_hass import build_mock_hass

    return build_mock_hass(mock_client)


@pytest.fixture  # type: ignore[untyped-decorator]
def data(hass: MagicMock, mock_client: MagicMock) -> dict[str, Any]:
    """Fixture for common test data (coordinator)."""
    # homeassistant.util
    util_mod = ha_stubs.stub(
        "homeassistant.util", slugify=lambda x: x.lower().replace(" ", "_")
    )  # noqa: E501
    dt_mod = ha_stubs.stub(
        "homeassistant.util.dt", utcnow=lambda: None, now=lambda: None
    )  # noqa: E501
    util_mod.dt = dt_mod
    sw_mod = ha_stubs.stub("homeassistant.util.search_web", is_safe_url=lambda _: True)
    util_mod.search_web = sw_mod

    # pytest_homeassistant_custom_component.common
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.whatsapp.const import CONF_API_KEY, CONF_URL

    entry = MockConfigEntry(
        domain="whatsapp", data={CONF_URL: "test", CONF_API_KEY: "mock"}
    )  # noqa: E501
    entry.add_to_hass(hass)

    coordinator = ha_stubs.DataUpdateCoordinator(hass, mock_client, entry)

    # Override async_refresh to actually call _async_update_data (like the real HA does)
    # This allows test_connection_lost_notification to verify ir.async_create_issue is called  # noqa: E501
    async def _real_refresh() -> None:
        try:
            from custom_components.whatsapp.coordinator import (
                WhatsAppDataUpdateCoordinator,
            )

            # TODO: Refactor test `_real_refresh` mocking injection
            # using `object.__new__` directly skips validation and requires manually
            # wiring internal dependencies like `client`, `entry`, `data`, and
            # `_listeners`.
            # This should be replaced with a real test initialization helper or by
            # invoking `__init__` normally to ensure structural changes fail loudly.
            # Tracking issue: [TODO]
            real_coord = object.__new__(WhatsAppDataUpdateCoordinator)
            real_coord.hass = hass
            real_coord.client = mock_client
            real_coord.entry = entry
            real_coord.data = coordinator.data
            real_coord._listeners = coordinator._listeners
            result = await real_coord._async_update_data()
            coordinator.data = result
            for listener in coordinator._listeners:
                if callable(listener):
                    listener()
        except Exception:
            # Still notify listeners on error
            for listener in coordinator._listeners:
                if callable(listener):
                    listener()
            raise

    coordinator.async_refresh = _real_refresh  # type: ignore[method-assign,assignment]
    # coordinator already has default data from ha_stubs.py

    return {"coordinator": coordinator, "entry": entry}


@pytest.fixture
def expected_lingering_tasks() -> bool:
    """Allow lingering mock poll/session tasks in live integration tests."""
    return True
