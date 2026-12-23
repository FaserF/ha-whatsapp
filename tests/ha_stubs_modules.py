"""Home Assistant stub module registration helpers for tests."""

from __future__ import annotations

import sys
from typing import Any
from unittest.mock import MagicMock


def _build_ha_stub_modules() -> None:
    """Create lightweight stub modules so `import homeassistant.*` works."""
    from ha_stubs import (
        _LOGGER,
        Bus,
        ConfigEntryAuthFailed,
        ConfigEntryNotReady,
        ConfigEntryState,
        ConfigFlow,
        ConfirmRepairFlow,
        CoordinatorEntity,
        DataUpdateCoordinator,
        EntityCategory,
        FlowResultType,
        HomeAssistantError,
        MockConfigEntry,
        OptionsFlow,
        Platform,
        RepairsFlow,
        ServiceCall,
        ServiceValidationError,
        SupportsResponse,
        _stub,
        mock_add_entities,
        redact,
    )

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
