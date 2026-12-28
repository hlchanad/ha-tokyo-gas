"""Tests for statistic naming utilities."""

# pylint: disable=too-few-public-methods

from custom_components.tokyo_gas.const import CONF_STAT_LABEL_ELECTRICITY_USAGE
from custom_components.tokyo_gas.util import (
    get_statistic_id,
    get_statistic_name_for_electricity_usage,
)


class Entry:
    """Small config entry fixture for utility tests."""

    def __init__(self, data):
        self.data = data


def test_statistic_id_lowercases_entry_id():
    """Statistic IDs use a lowercased entry ID."""
    assert get_statistic_id("AbC-123", "electricity_usage") == (
        "tokyo_gas:abc-123_electricity_usage"
    )


def test_statistic_name_uses_custom_label():
    """A configured label is returned for the electricity statistic."""
    entry = Entry({CONF_STAT_LABEL_ELECTRICITY_USAGE: "Home usage"})
    assert get_statistic_name_for_electricity_usage(entry) == "Home usage"


def test_statistic_name_uses_default_label():
    """The default label is returned when no custom label is configured."""
    assert get_statistic_name_for_electricity_usage(Entry({})) == (
        "Electricity Usage (Tokyo Gas)"
    )
