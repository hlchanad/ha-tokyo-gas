"""Provide lightweight Home Assistant dependencies for offline unit tests."""

# pylint: disable=no-member,too-few-public-methods

import importlib.util
import sys
import types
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
        """Minimal base class for importing the integration config flow."""

        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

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
