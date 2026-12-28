"""Tests for config entry migration."""

# pylint: disable=too-few-public-methods

from unittest.mock import Mock

import pytest

from custom_components.tokyo_gas import async_migrate_entry


class Entry:
    """Config entry fixture with legacy fields."""

    def __init__(self, data, title="person@example.com", version=1):
        self.data = data
        self.title = title
        self.version = version


@pytest.mark.parametrize("label", ["Gas account", None])
async def test_migration_removes_legacy_data_and_updates_entry(label):
    """Migration removes retired credentials and updates title and version."""
    data = {
        "username": "old-user",
        "password": "old-password",
        "customer_number": "old-number",
        "api_token": "token",
        "domain": "http://localhost",
        "trigger_time": "14:00:00",
        "electricity_usage_label": label,
    }
    entry = Entry(data)
    manager = Mock()
    hass = Mock(config_entries=manager)
    assert await async_migrate_entry(hass, entry) is True
    kwargs = manager.async_update_entry.call_args.kwargs
    assert kwargs["data"] == {
        "api_token": "token",
        "domain": "http://localhost",
        "trigger_time": "14:00:00",
        "electricity_usage_label": label,
    }
    assert kwargs["title"] == (label or "Tokyo Gas")
    assert kwargs["version"] == 2
    assert kwargs["minor_version"] == 1


async def test_migration_leaves_version_two_entry_untouched():
    """Version two entries are not passed to the update API."""
    entry = Entry({"api_token": "token"}, title="Existing", version=2)
    manager = Mock()
    assert await async_migrate_entry(Mock(config_entries=manager), entry) is True
    manager.async_update_entry.assert_not_called()
