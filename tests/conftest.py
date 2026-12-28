"""Provide lightweight Home Assistant dependencies for offline unit tests."""

# pylint: disable=no-member,too-few-public-methods

import importlib.util
import sys
import types
from datetime import datetime, timezone
from enum import Enum


if importlib.util.find_spec("homeassistant") is None:
    homeassistant = types.ModuleType("homeassistant")
    homeassistant.__path__ = []
    sys.modules["homeassistant"] = homeassistant

    const = types.ModuleType("homeassistant.const")

    class Platform(Enum):
        """Subset of Home Assistant platforms used by the component."""

        SENSOR = "sensor"

    class UnitOfEnergy(Enum):
        """Subset of Home Assistant energy units used by the component."""

        KILO_WATT_HOUR = "kWh"

    const.Platform = Platform
    const.CONF_DOMAIN = "domain"
    const.CONF_TRIGGER_TIME = "trigger_time"
    const.UnitOfEnergy = UnitOfEnergy
    sys.modules["homeassistant.const"] = const

    config_entries = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        """Minimal config entry accepted by component utility functions."""

        def __init__(self, data=None, entry_id="entry", title="Tokyo Gas", version=1):
            self.data = data or {}
            self.entry_id = entry_id
            self.title = title
            self.version = version

    class ConfigFlow:
        """Minimal base class for importing and testing the config flow."""

        unique_id = None

        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

        def async_create_entry(self, title, data):
            """Return a create-entry flow result."""
            return {"type": "create_entry", "title": title, "data": data}

        def async_show_form(self, **kwargs):
            """Return a show-form flow result."""
            return {"type": "form", **kwargs}

        def async_update_reload_and_abort(self, entry, **kwargs):
            """Return an abort flow result after recording updates."""
            return {"type": "abort", "entry": entry, **kwargs}

        def async_abort(self, *, reason):
            """Return an abort flow result."""
            return {"type": "abort", "reason": reason}

        def _async_current_entries(self):
            """Return currently configured entries."""
            return []

        async def async_set_unique_id(self, unique_id):
            """Record the flow unique_id."""
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self):
            """No-op duplicate check for offline stub."""
            return None

    config_entries.ConfigEntry = ConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.ConfigFlowResult = dict
    sys.modules["homeassistant.config_entries"] = config_entries

    core = types.ModuleType("homeassistant.core")

    class HomeAssistant:
        """Home Assistant placeholder for type annotations."""

    class ServiceCall:
        """Service call placeholder for type annotations."""

    core.HomeAssistant = HomeAssistant
    core.ServiceCall = ServiceCall
    sys.modules["homeassistant.core"] = core

    def module(name):
        """Create and register a package-like module."""
        result = types.ModuleType(name)
        result.__path__ = []
        sys.modules[name] = result
        return result

    helpers = module("homeassistant.helpers")
    helpers.recorder = module("homeassistant.helpers.recorder")
    helpers.recorder.get_instance = lambda _hass: None
    helpers.event = module("homeassistant.helpers.event")
    helpers.event.async_track_time_change = lambda *_args, **_kwargs: lambda: None
    helpers.typing = module("homeassistant.helpers.typing")
    helpers.typing.ConfigType = dict
    helpers.aiohttp_client = module("homeassistant.helpers.aiohttp_client")
    helpers.aiohttp_client.async_get_clientsession = lambda _hass: None
    helpers.entity_registry = module("homeassistant.helpers.entity_registry")

    class RegistryEntry:
        """Entity registry placeholder for type annotations."""

    helpers.entity_registry.RegistryEntry = RegistryEntry
    helpers.issue_registry = module("homeassistant.helpers.issue_registry")

    class IssueSeverity(Enum):
        """Issue severity placeholder."""

        ERROR = "error"

    helpers.issue_registry.IssueSeverity = IssueSeverity
    helpers.issue_registry.async_create_issue = lambda **_kwargs: None
    helpers.issue_registry.async_delete_issue = lambda **_kwargs: None

    selector = module("homeassistant.helpers.selector")

    class TextSelectorType(Enum):
        """Subset of Home Assistant text selector types."""

        URL = "url"
        PASSWORD = "password"

    class TextSelectorConfig:
        """Minimal text selector config."""

        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class TextSelector:
        """Minimal text selector."""

        def __init__(self, config):
            self.config = config

    class TimeSelectorConfig:
        """Minimal time selector config."""

    class TimeSelector:
        """Minimal time selector."""

        def __init__(self, config):
            self.config = config

    selector.TextSelector = TextSelector
    selector.TextSelectorConfig = TextSelectorConfig
    selector.TextSelectorType = TextSelectorType
    selector.TimeSelector = TimeSelector
    selector.TimeSelectorConfig = TimeSelectorConfig

    components = module("homeassistant.components")
    recorder = module("homeassistant.components.recorder")
    recorder.models = module("homeassistant.components.recorder.models")

    class StatisticMeanType(Enum):
        """Statistic mean placeholder."""

        NONE = 0

    class StatisticMetaData(dict):
        """Dictionary metadata supporting Home Assistant keyword construction."""

        def __init__(self, **kwargs):
            super().__init__(**kwargs)

    recorder.models.StatisticData = dict
    recorder.models.StatisticMeanType = StatisticMeanType
    recorder.models.StatisticMetaData = StatisticMetaData
    recorder.statistics = module("homeassistant.components.recorder.statistics")
    recorder.statistics.async_add_external_statistics = lambda *_args, **_kwargs: None
    recorder.statistics.get_last_statistics = lambda *_args, **_kwargs: {}
    recorder.statistics.statistics_during_period = lambda *_args, **_kwargs: {}
    sensor = module("homeassistant.components.sensor")

    class SensorEntity:
        """Sensor placeholder for importing the integration."""

    class SensorEntityDescription:
        """Minimal sensor description."""

        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    sensor.SensorEntity = SensorEntity
    sensor.SensorEntityDescription = SensorEntityDescription
    device_registry = module("homeassistant.helpers.device_registry")

    class DeviceInfo(dict):
        """Minimal device info mapping."""

    class DeviceEntryType(Enum):
        """Device entry type placeholder."""

        SERVICE = "service"

    device_registry.DeviceInfo = DeviceInfo
    device_registry.DeviceEntryType = DeviceEntryType
    entity_platform = module("homeassistant.helpers.entity_platform")
    entity_platform.AddEntitiesCallback = object

    voluptuous = types.ModuleType("voluptuous")

    class Marker:
        """Minimal voluptuous schema key marker."""

        def __init__(self, schema, default=None):
            self.schema = schema
            self.default = default

    class Schema:
        """Minimal voluptuous schema container."""

        def __init__(self, schema):
            self.schema = schema

    voluptuous.Optional = Marker
    voluptuous.Required = Marker
    voluptuous.Schema = Schema
    sys.modules["voluptuous"] = voluptuous

    aiohttp = types.ModuleType("aiohttp")

    class ClientTimeout:
        """Minimal aiohttp timeout."""

        def __init__(self, total=None):
            self.total = total

    class ClientSession:
        """Minimal aiohttp session placeholder."""

    aiohttp.ClientTimeout = ClientTimeout
    aiohttp.ClientSession = ClientSession
    sys.modules["aiohttp"] = aiohttp

    sqlalchemy = types.ModuleType("sqlalchemy")
    sqlalchemy.text = lambda query: query
    sys.modules["sqlalchemy"] = sqlalchemy

    util = module("homeassistant.util")
    dt_mod = module("homeassistant.util.dt")
    dt_mod.now = lambda: datetime.now(timezone.utc)
    util.dt = dt_mod
