"""Tests for Tokyo Gas sensor setup."""

from types import SimpleNamespace
from unittest.mock import Mock

from custom_components.tokyo_gas.sensor import TokyoGasSensor, async_setup_entry


async def test_sensor_setup_registers_statistic_id_entity():
    """Sensor setup registers one entity carrying the formatted statistic ID."""
    add_entities = Mock()
    entry = SimpleNamespace(entry_id="AbC123")
    await async_setup_entry(None, entry, add_entities)
    add_entities.assert_called_once()
    sensor = add_entities.call_args.args[0][0]
    assert isinstance(sensor, TokyoGasSensor)
    assert sensor.entity_id == "sensor.abc123_electricity_usage_stat_id"
    assert sensor.native_value if hasattr(sensor, "native_value") else getattr(
        sensor, "_attr_native_value"
    ) == "tokyo_gas:abc123_electricity_usage"


def test_sensor_without_value_skips_native_value():
    """Constructing a sensor with no value leaves native value unset."""
    description = SimpleNamespace(key="electricity_usage_stat_id", name="Stat ID")
    sensor = TokyoGasSensor("entry1", description, value=None)
    assert getattr(sensor, "_attr_native_value", None) is None
