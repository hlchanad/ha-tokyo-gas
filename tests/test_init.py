"""Tests for integration setup, scheduling, and unload."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import custom_components.tokyo_gas as component
from custom_components.tokyo_gas.const import DOMAIN


async def test_setup_registers_fetch_service():
    """Component async_setup registers the fetch_electricity_usage service."""
    hass = Mock()
    assert await component.async_setup(hass, {}) is True
    hass.services.async_register.assert_called_once_with(
        DOMAIN,
        "fetch_electricity_usage",
        component.handle_service_fetch_electricity_usage,
    )


async def test_async_setup_and_unload_entry_manage_schedule():
    """Setup tracks the schedule, replaces duplicates, and unload cleans up."""
    unsub_old = Mock()
    unsub_new = Mock()
    hass = SimpleNamespace(
        data={DOMAIN: {"entry1": {"unsubscribe": unsub_old}}},
        config_entries=Mock(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(),
        ),
    )
    entry = SimpleNamespace(
        entry_id="entry1",
        data={
            "domain": "http://localhost:8000",
            "api_token": "tok",
            "trigger_time": "14:00:00",
        },
    )
    with patch.object(component, "async_track_time_change", return_value=unsub_new) as track:
        assert await component.async_setup_entry(hass, entry) is True
    assert track.call_args.kwargs["hour"] == 14
    assert track.call_args.kwargs["minute"] == 0
    assert track.call_args.kwargs["second"] == 0
    hass.config_entries.async_forward_entry_setups.assert_awaited_once()
    assert await component.async_unload_entry(hass, entry) is True
    unsub_new.assert_called_once()
    assert "entry1" not in hass.data[DOMAIN]
    hass.config_entries.async_unload_platforms.assert_awaited_once()
