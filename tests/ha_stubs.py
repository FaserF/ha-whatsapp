"""Shared Home Assistant stub modules for testing."""

import logging
import sys
import types
from collections.abc import Callable
from typing import Any, cast
from unittest.mock import MagicMock

_LOGGER = logging.getLogger(__name__)

if sys.platform == "win32":
    sys.modules.setdefault("fcntl", MagicMock())
    sys.modules.setdefault("resource", MagicMock())

# --- Singleton Classes to ensure identity across reloads ---


def _get_or_create_class(name: str, base: type = object) -> type:
    attr = f"_ha_stub_{name}"
    if not hasattr(sys, attr):
        # Create the class
        if base is Exception:

            class StubError(Exception):
                pass

            cls = StubError
        else:

            class StubClass(base):  # type: ignore[misc, valid-type]
                pass

            cls = StubClass

        cls.__name__ = name
        # Determine module name
        mod_prefix = "homeassistant"
        if name in [
            "HomeAssistantError",
            "ServiceValidationError",
            "ConfigEntryAuthFailed",
            "ConfigEntryNotReady",
        ]:
            mod_prefix = "homeassistant.exceptions"
        elif name in ["DataUpdateCoordinator", "CoordinatorEntity"]:
            mod_prefix = "homeassistant.helpers.update_coordinator"
        elif name in ["ConfigFlow", "OptionsFlow"]:
            mod_prefix = "homeassistant.config_entries"

        cls.__module__ = mod_prefix
        setattr(sys, attr, cls)

    return cast(type, getattr(sys, attr))


# Exceptions
HomeAssistantError = _get_or_create_class("HomeAssistantError", Exception)
ServiceValidationError = _get_or_create_class(
    "ServiceValidationError", HomeAssistantError
)
ConfigEntryAuthFailed = _get_or_create_class(
    "ConfigEntryAuthFailed", HomeAssistantError
)
ConfigEntryNotReady = _get_or_create_class("ConfigEntryNotReady", HomeAssistantError)


# Core
class ServiceCall:
    def __init__(
        self,
        hass_or_domain: Any,
        domain_or_service: str = "",
        service_or_data: str | dict[str, Any] = "",
        data: dict[str, Any] | None = None,
        **_kwargs: Any,
    ) -> None:
        # Support both old (domain, service, data) and new (hass, domain, service, data)
        # HA 2025+ added hass as first positional argument.
        if isinstance(hass_or_domain, str):
            # Old-style: ServiceCall(domain, service, data)
            domain = hass_or_domain
            service: str = domain_or_service
            real_data: dict[str, Any] | None = (
                service_or_data if isinstance(service_or_data, dict) else data
            )
        else:
            # New-style: ServiceCall(hass, domain, service, data)
            self.hass = hass_or_domain
            domain = domain_or_service
            service = service_or_data if isinstance(service_or_data, str) else ""
            real_data = service_or_data if isinstance(service_or_data, dict) else data
        self.domain = domain
        self.service = service
        self.data = real_data if real_data is not None else {}


class SupportsResponse:
    NONE = 0
    OPTIONAL = 1
    ONLY = 2


class Bus:
    def __init__(self) -> None:
        self.async_fire = MagicMock()
        self.async_fire_internal = MagicMock()
        self.async_listen = MagicMock()
        self.async_listen_once = MagicMock()


# Const
class Platform:
    BINARY_SENSOR = "binary_sensor"
    BUTTON = "button"
    NOTIFY = "notify"
    SENSOR = "sensor"
    SWITCH = "switch"


class EntityCategory:
    CONFIG = "config"
    DIAGNOSTIC = "diagnostic"


# Helpers
# Use _get_or_create_class for Coordinator to ensure identity
_DataUpdateCoordinatorBase = _get_or_create_class("DataUpdateCoordinator")


class DataUpdateCoordinator(_DataUpdateCoordinatorBase):  # type: ignore[valid-type, misc]
    def __init__(self, hass: Any, *_args: Any, **kwargs: Any) -> None:
        self.hass = hass
        self.data: Any = None
        self._listeners: list[Callable[[], None]] = []
        if "config_entry" in kwargs:
            self.config_entry = kwargs["config_entry"]

    def __class_getitem__(cls, _: Any) -> Any:
        return cls

    async def async_config_entry_first_refresh(self) -> None:
        if hasattr(self, "_async_update_data"):
            res = self._async_update_data()
            if hasattr(res, "__await__"):
                self.data = await res
            else:
                self.data = res

    async def async_refresh(self) -> None:
        await self.async_config_entry_first_refresh()
        if hasattr(self.hass, "_mock_entities"):
            for entity in self.hass._mock_entities:
                if getattr(entity, "coordinator", None) is self:
                    from ha_stubs import mock_add_entities

                    mock_add_entities(self.hass, [entity])

    async def async_request_refresh(self) -> None:
        await self.async_refresh()
        for listener in list(self._listeners):
            listener()

    def async_set_updated_data(self, data: Any) -> None:
        self.data = data
        for listener in list(self._listeners):
            listener()

    def async_add_listener(
        self, update_callback: Callable[[], None]
    ) -> Callable[[], None]:
        self._listeners.append(update_callback)
        return lambda: self._listeners.remove(update_callback)


_CoordinatorEntityBase = _get_or_create_class("CoordinatorEntity")


class CoordinatorEntity(_CoordinatorEntityBase):  # type: ignore[valid-type, misc]
    def __init__(self, coordinator: Any) -> None:
        self.coordinator = coordinator
        self.hass: Any = None
        self.entity_id: str | None = None
        coordinator.async_add_listener(self.async_write_ha_state)

    @property
    def unique_id(self) -> str | None:
        return getattr(self, "_attr_unique_id", None)

    @property
    def available(self) -> bool:
        return getattr(self.coordinator, "last_update_success", True)

    def __class_getitem__(cls, _: Any) -> Any:
        return cls

    def async_write_ha_state(self) -> None:
        if self.hass and self.entity_id:
            is_on_attr = getattr(type(self), "is_on", None)
            if isinstance(is_on_attr, property):
                state = "on" if self.is_on else "off"
            else:
                is_on_val = getattr(self, "is_on", None)
                if is_on_val is not None:
                    state = "on" if is_on_val else "off"
                else:
                    state = getattr(self, "state", None)
                    if state is None:
                        native = getattr(self, "native_value", None)
                        if native is not None:
                            state = str(native)

            self.hass.states.async_set_state(
                self.entity_id, state, getattr(self, "extra_state_attributes", {})
            )


# Flow
class FlowResultType:
    FORM = "form"
    ABORT = "abort"
    CREATE_ENTRY = "create_entry"


class ConfigFlow:
    def __init_subclass__(cls, **_kwargs: Any) -> None:
        pass

    def __init__(self) -> None:
        self.hass: Any = None
        self.context: dict[str, Any] = {}

    def _get_reconfigure_entry(self) -> Any:
        entry_id = self.context.get("entry_id")
        if self.hass and entry_id:
            return self.hass.config_entries.async_get_entry(entry_id)
        return None

    def async_show_form(self, step_id: str, **kwargs: Any) -> dict[str, Any]:
        return {"type": "form", "step_id": step_id, "errors": kwargs.get("errors")}

    def async_create_entry(self, title: str, data: Any) -> dict[str, Any]:
        return {"type": "create_entry", "title": title, "data": data, "version": 1}

    def async_update_reload_and_abort(
        self,
        entry: Any,
        *,
        data: Any = None,
        reason: str = "reauth_successful",
    ) -> dict[str, Any]:
        if data and hasattr(entry, "data"):
            entry.data.update(data)
        return {"type": "abort", "reason": reason}

    def async_abort(
        self, reason: str, description_placeholders: Any = None
    ) -> dict[str, Any]:
        return {
            "type": "abort",
            "reason": reason,
            "description_placeholders": description_placeholders,
        }

    async def async_set_unique_id(
        self, unique_id: str, *, _raise_on_progress: bool = True
    ) -> Any:
        return unique_id

    def _abort_if_unique_id_configured(
        self, *, updates: Any = None, reload_on_update: bool = True
    ) -> None:
        pass


class OptionsFlow:
    def __init_subclass__(cls, **_kwargs: Any) -> None:
        pass

    def __init__(self, config_entry: Any) -> None:
        self.config_entry = config_entry
        self.hass: Any = None


class RepairsFlow(ConfigFlow):
    pass


class ConfirmRepairFlow(RepairsFlow):
    pass


# --- Utilities ---


def redact(data: Any, keys: list[str]) -> Any:
    if isinstance(data, dict):
        return {
            k: "**REDACTED**" if k in keys else redact(v, keys) for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact(item, keys) for item in data]
    return data


def _stub(name: str, **kwargs: Any) -> Any:
    """Stub a module."""
    if name in sys.modules:
        mod = sys.modules[name]
    else:
        mod = types.ModuleType(name)
        sys.modules[name] = mod
    mod.__path__ = []
    for k, v in kwargs.items():
        setattr(mod, k, v)
    mod._is_stub = True  # type: ignore[attr-defined]
    return mod


stub = _stub


def mock_add_entities(
    hass: Any, entities: list[Any], update_before_add: bool = False
) -> None:
    if not hasattr(hass, "_mock_entities"):
        hass._mock_entities = []
    for entity in entities:
        entity.hass = hass
        if entity not in hass._mock_entities:
            hass._mock_entities.append(entity)
        if not getattr(entity, "entity_id", None):
            domain = "sensor"
            if hasattr(entity, "is_on"):
                domain = "binary_sensor"

            has_stat = hasattr(entity, "_stat_key") and entity._stat_key
            if domain == "sensor" and has_stat:
                stat = entity._stat_key
                if stat == "uptime":
                    entity.entity_id = "sensor.whatsapp_uptime"
                else:
                    entity.entity_id = f"sensor.whatsapp_messages_{stat}"
            elif domain == "binary_sensor":
                key = getattr(entity, "_attr_translation_key", None) or getattr(
                    entity, "translation_key", None
                )
                if key and key != "connection":
                    entity.entity_id = f"binary_sensor.whatsapp_{key}"
                else:
                    entity.entity_id = "binary_sensor.whatsapp"
            elif hasattr(entity, "translation_key") and entity.translation_key:
                entity.entity_id = f"{domain}.whatsapp_{entity.translation_key}"
            elif hasattr(entity, "name") and entity.name:
                name = entity.name.lower().replace(" ", "_")
                entity.entity_id = f"{domain}.{name}"
            else:
                entity.entity_id = f"{domain}.whatsapp"

        attr = getattr(entity, "extra_state_attributes", {}) or {}
        is_on_attr = getattr(type(entity), "is_on", None)
        if isinstance(is_on_attr, property):
            state_str = "on" if entity.is_on else "off"
        else:
            state_val = getattr(entity, "is_on", None)
            if state_val is not None:
                state_str = "on" if state_val else "off"
            else:
                native_val = getattr(entity, "native_value", None)
                if native_val is not None:
                    state_str = str(native_val)
                else:
                    state_str = str(getattr(entity, "state", "unknown"))
        if hasattr(hass, "states") and hasattr(hass.states, "async_set_state"):
            hass.states.async_set_state(entity.entity_id, state_str, attr)
        if update_before_add and hasattr(entity, "async_update"):
            pass


class ConfigEntryState:
    LOADED = "loaded"
    NOT_LOADED = "not_loaded"
    SETUP_ERROR = "setup_error"
    SETUP_IN_PROGRESS = "setup_in_progress"


class MockConfigEntry:
    def __init__(
        self,
        domain: str = "whatsapp",
        data: dict[str, Any] | None = None,
        entry_id: str | None = None,
        options: dict[str, Any] | None = None,
        title: str = "Mock Title",
        **kwargs: Any,
    ) -> None:
        self.domain = domain
        self.data = data or {}
        if entry_id is None:
            import uuid

            entry_id = uuid.uuid4().hex
        self.entry_id = entry_id
        self.options = options or {}
        self.title = title
        self.unique_id = kwargs.get("unique_id")
        self.version = kwargs.get("version", 1)
        self.state = ConfigEntryState.SETUP_IN_PROGRESS

    def async_on_unload(self, func: Callable[..., Any]) -> None:
        pass

    def async_create_background_task(
        self, hass: Any, target: Any, name: str | None = None
    ) -> Any:
        if hasattr(hass, "async_create_task"):
            return hass.async_create_task(target, name=name)
        import asyncio

        return asyncio.create_task(target)

    def add_update_listener(self, _func: Callable[..., Any]) -> Callable[[], None]:
        return lambda: None

    def as_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "domain": self.domain,
            "title": self.title,
            "data": self.data,
            "options": self.options,
            "unique_id": self.unique_id,
            "version": self.version,
        }

    def add_to_hass(self, hass: Any) -> None:
        if "entries" not in hass.data:
            hass.data["entries"] = {}
        hass.data["entries"][self.entry_id] = self
        if self.domain not in hass.data:
            hass.data[self.domain] = {}


def _build_ha_stub_modules() -> None:
    """Create lightweight stub modules so `import homeassistant.*` works."""
    for sub in [
        "dhcp",
        "ssdp",
        "mqtt",
        "bluetooth",
        "usb",
        "hassio",
        "esphome",
        "zeroconf",
    ]:
        mod_name = f"homeassistant.helpers.service_info.{sub}"
        if mod_name not in sys.modules:
            try:
                import importlib

                importlib.import_module(mod_name)
            except Exception:
                _stub(mod_name)

    if "homeassistant" in sys.modules:
        if getattr(sys.modules["homeassistant"], "_is_stub", False):
            return
        # Real Home Assistant is already imported in sys.modules
        return
    try:
        import homeassistant  # noqa: F401

        if not getattr(sys.modules["homeassistant"], "_is_stub", False):
            return
    except ImportError:
        pass

    _LOGGER.debug("Building HA stubs...")

    # homeassistant.exceptions
    _stub(
        "homeassistant.exceptions",
        HomeAssistantError=HomeAssistantError,
        ServiceValidationError=ServiceValidationError,
        ConfigEntryAuthFailed=ConfigEntryAuthFailed,
        ConfigEntryNotReady=ConfigEntryNotReady,
    )

    # homeassistant.core
    _stub(
        "homeassistant.core",
        HomeAssistant=object,
        callback=lambda f: f,
        ServiceCall=ServiceCall,
        SupportsResponse=SupportsResponse,
        Bus=Bus,
    )

    # homeassistant.const
    _stub(
        "homeassistant.const",
        CONF_URL="url",
        CONF_API_KEY="api_key",
        Platform=Platform,
        EntityCategory=EntityCategory,
    )

    # homeassistant.helpers
    helpers = _stub("homeassistant.helpers")

    # homeassistant.helpers.update_coordinator
    _stub(
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=DataUpdateCoordinator,
        CoordinatorEntity=CoordinatorEntity,
        UpdateFailed=Exception,
    )

    # homeassistant.helpers.config_validation
    cv_mod = _stub(
        "homeassistant.helpers.config_validation",
        string=str,
        ensure_list=list,
        boolean=bool,
        match_all=lambda x: x,
        positive_int=int,
        config_entry_only_config_schema=lambda *args, **kwargs: MagicMock(),
    )

    # homeassistant.helpers.entity_registry
    registry_instance = MagicMock()
    registry_instance.entities = {}
    registry_instance.async_update_entity = MagicMock()
    _stub(
        "homeassistant.helpers.entity_registry",
        async_get=MagicMock(return_value=registry_instance),
        async_entries_for_config_entry=MagicMock(return_value=[]),
    )

    # homeassistant.helpers.device_registry
    _stub(
        "homeassistant.helpers.device_registry",
        DeviceInfo=dict,
    )

    class ZeroconfServiceInfo:
        def __init__(self, **kwargs: Any) -> None:
            for k, v in kwargs.items():
                setattr(self, k, v)
            if not hasattr(self, "host"):
                self.host = str(
                    kwargs.get("ip_address") or kwargs.get("hostname") or "localhost"
                )

    # homeassistant.helpers.service_info.zeroconf
    _stub("homeassistant.helpers.service_info")
    _stub(
        "homeassistant.helpers.service_info.zeroconf",
        ZeroconfServiceInfo=ZeroconfServiceInfo,
    )

    # homeassistant.components.hassio
    _stub(
        "homeassistant.components.hassio",
        is_hassio=lambda _: False,
        AddonManager=MagicMock,
        AddonState=MagicMock(NOT_INSTALLED="not_installed"),
    )

    # homeassistant.helpers.issue_registry
    ir_create_issue = MagicMock()
    ir_mod = _stub(
        "homeassistant.helpers.issue_registry",
        async_get=MagicMock(),
        IssueSeverity=MagicMock(),
        async_delete_issue=MagicMock(),
        async_create_issue=ir_create_issue,
    )
    helpers.issue_registry = ir_mod

    # homeassistant.helpers.entity_platform
    platform_mod = _stub("homeassistant.helpers.entity_platform")
    platform_mod.AddEntitiesCallback = mock_add_entities

    # homeassistant.helpers.typing
    _stub("homeassistant.helpers.typing", ConfigType=dict, DiscoveryInfoType=dict)

    # homeassistant.components.notify
    _stub(
        "homeassistant.components.notify",
        ATTR_DATA="data",
        ATTR_MESSAGE="message",
        ATTR_TARGET="target",
        BaseNotificationService=object,
        NotifyEntity=type(
            "NotifyEntity",
            (object,),
            {"_async_record_notification": lambda _self: None},
        ),
    )

    # homeassistant.data_entry_flow
    _stub(
        "homeassistant.data_entry_flow",
        FlowResultType=FlowResultType,
        AbortFlow=Exception,
        FlowResult=dict,
    )

    # homeassistant.config_entries
    _stub(
        "homeassistant.config_entries",
        ConfigEntry=object,
        ConfigEntryState=ConfigEntryState,
        ConfigFlow=ConfigFlow,
        OptionsFlow=OptionsFlow,
        ConfigFlowResult=dict,
        SOURCE_USER="user",
        SOURCE_REAUTH="reauth",
        SOURCE_RECONFIGURE="reconfigure",
        SOURCE_ZEROCONF="zeroconf",
    )

    # voluptuous
    vol_mod = _stub("voluptuous")
    vol_mod.Schema = lambda s, **_: s
    vol_mod.Optional = lambda *a, **_: a[0]
    vol_mod.Required = lambda *a, **_: a[0]
    vol_mod.Any = lambda *a, **_: a[0]
    vol_mod.Marker = object
    vol_mod.In = lambda x: x
    vol_mod.All = lambda *x: x[0]
    vol_mod.Length = lambda **x: x
    vol_mod.Coerce = lambda x: x

    # probatio
    sys.modules["probatio"] = vol_mod

    # Finalize parents
    ha = _stub("homeassistant")
    ha.core = sys.modules["homeassistant.core"]
    ha.exceptions = sys.modules["homeassistant.exceptions"]
    ha.const = sys.modules["homeassistant.const"]
    ha.helpers = sys.modules["homeassistant.helpers"]
    ha.helpers.update_coordinator = sys.modules[
        "homeassistant.helpers.update_coordinator"
    ]
    ha.helpers.config_validation = cv_mod
    ha.helpers.entity_registry = sys.modules["homeassistant.helpers.entity_registry"]
    ha.helpers.device_registry = sys.modules["homeassistant.helpers.device_registry"]
    ha.helpers.service_info = _stub("homeassistant.helpers.service_info")
    ha.helpers.service_info.zeroconf = sys.modules[
        "homeassistant.helpers.service_info.zeroconf"
    ]
    ha.helpers.issue_registry = ir_mod
    ha.helpers.entity_platform = platform_mod
    ha.helpers.typing = sys.modules["homeassistant.helpers.typing"]

    components = _stub("homeassistant.components")
    ha.components = components
    components.notify = sys.modules["homeassistant.components.notify"]
    components.hassio = sys.modules["homeassistant.components.hassio"]

    # components.binary_sensor / sensor / button / switch
    _stub(
        "homeassistant.components.binary_sensor",
        BinarySensorDeviceClass=MagicMock(),
        BinarySensorEntity=object,
    )
    _stub(
        "homeassistant.components.sensor",
        SensorDeviceClass=MagicMock(),
        SensorEntity=object,
        SensorStateClass=MagicMock(),
    )
    _stub(
        "homeassistant.components.button",
        ButtonEntity=object,
    )
    _stub(
        "homeassistant.components.switch",
        SwitchEntity=object,
    )

    # components.diagnostics
    components.diagnostics = _stub(
        "homeassistant.components.diagnostics", async_redact_data=redact
    )

    # helpers.service
    ha.helpers.service = _stub(
        "homeassistant.helpers.service", async_register_admin_service=MagicMock()
    )

    # components.repairs
    repairs_mod = _stub(
        "homeassistant.components.repairs",
        RepairsFlow=RepairsFlow,
        ConfirmRepairFlow=ConfirmRepairFlow,
        RepairsFlowResult=object,
    )
    components.repairs = repairs_mod

    # homeassistant.util
    util_mod = _stub(
        "homeassistant.util", slugify=lambda x: x.lower().replace(" ", "_")
    )
    import datetime

    dt_mod = _stub(
        "homeassistant.util.dt",
        utcnow=lambda: datetime.datetime.now(datetime.UTC),
        utc_from_timestamp=lambda ts: datetime.datetime.fromtimestamp(ts, datetime.UTC),
        now=lambda: datetime.datetime.now(),
        as_local=lambda dt: dt,
    )
    util_mod.dt = dt_mod
    util_mod.search_web = _stub(
        "homeassistant.util.search_web", is_safe_url=lambda _: True
    )

    # pytest_homeassistant_custom_component.common
    pytest_ha_mod = _stub("pytest_homeassistant_custom_component")
    pytest_ha_common_mod = _stub(
        "pytest_homeassistant_custom_component.common", MockConfigEntry=MockConfigEntry
    )
    pytest_ha_mod.common = pytest_ha_common_mod

    ha._is_stub = True
