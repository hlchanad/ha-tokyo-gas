"""Tests for service and schedule electricity usage fetching."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_component import fetch_electricity_usage as mod
from custom_component.const import DOMAIN


async def test_fetch_creates_issue_when_scheduled_api_returns_none():
    """Scheduled runs create an error issue when the scraper fails."""
    client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=None))
    meta = mod.StatisticMeta(id="tokyo_gas:abc_electricity_usage", name="Gas")
    with (
        patch.object(mod, "async_get_clientsession", return_value=None),
        patch.object(mod, "async_create_issue") as create_issue,
        patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
    ):
        await getattr(mod, "_fetch_electricity_usages")(
            hass=None,
            tokyo_gas=client,
            statistic_meta=meta,
            delta_days=1,
            report_issues=True,
        )
    create_issue.assert_called_once()
    insert.assert_not_awaited()


async def test_fetch_skips_when_manual_none_or_all_null():
    """Manual failures and all-null payloads skip insertion without issues."""
    meta = mod.StatisticMeta(id="stat", name="Gas")
    for payload in [None, [{"date": datetime(2026, 12, 1), "usage": None}]]:
        client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=payload))
        with (
            patch.object(mod, "async_get_clientsession", return_value=None),
            patch.object(mod, "async_create_issue") as create_issue,
            patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
        ):
            await getattr(mod, "_fetch_electricity_usages")(
                None, client, meta, 2, report_issues=False
            )
        create_issue.assert_not_called()
        insert.assert_not_awaited()


async def test_fetch_inserts_non_empty_usage_rows():
    """Valid zero and positive usage rows are forwarded to insert_statistics."""
    for rows in [
        [{"date": datetime(2026, 12, 1), "usage": 0.0}],
        [{"date": datetime(2026, 12, 1), "usage": 5.5}],
    ]:
        client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=rows))
        meta = mod.StatisticMeta(id="stat", name="Gas")
        with (
            patch.object(mod, "async_get_clientsession", return_value=None),
            patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
        ):
            await getattr(mod, "_fetch_electricity_usages")(None, client, meta, 1)
        insert.assert_awaited_once()


async def test_service_handler_validates_missing_dependencies():
    """Service handler fails fast when registry, entry, data, or state is missing."""
    base_data = {"statistic": "sensor.gas", "delta_days": 1}

    no_reg = SimpleNamespace(
        hass=SimpleNamespace(data={"entity_registry": Mock(async_get=lambda _e: None)}),
        data=base_data,
    )
    with pytest.raises(TypeError, match="Failed to find the entry data"):
        await mod.handle_service_fetch_electricity_usage(no_reg)

    reg_entry = SimpleNamespace(config_entry_id="entry1")
    no_cfg = SimpleNamespace(
        hass=SimpleNamespace(
            data={"entity_registry": Mock(async_get=lambda _e: reg_entry)},
            config_entries=Mock(async_get_entry=lambda _id: None),
        ),
        data=base_data,
    )
    with pytest.raises(ValueError, match="config entry"):
        await mod.handle_service_fetch_electricity_usage(no_cfg)

    cfg = SimpleNamespace(data={})
    no_data = SimpleNamespace(
        hass=SimpleNamespace(
            data={"entity_registry": Mock(async_get=lambda _e: reg_entry)},
            config_entries=Mock(async_get_entry=lambda _id: cfg),
        ),
        data=base_data,
    )
    with pytest.raises(ValueError, match="not initialized"):
        await mod.handle_service_fetch_electricity_usage(no_data)

    no_state = SimpleNamespace(
        hass=SimpleNamespace(
            data={
                "entity_registry": Mock(async_get=lambda _e: reg_entry),
                DOMAIN: {"entry1": {"tokyo_gas": object()}},
            },
            config_entries=Mock(async_get_entry=lambda _id: cfg),
            states=Mock(get=lambda _e: None),
        ),
        data=base_data,
    )
    with pytest.raises(ValueError, match="Entity state not found"):
        await mod.handle_service_fetch_electricity_usage(no_state)


async def test_service_and_schedule_handlers_dispatch_fetch():
    """Happy-path service and schedule handlers invoke the shared fetch helper."""
    reg_entry = SimpleNamespace(config_entry_id="entry1")
    cfg = SimpleNamespace(entry_id="entry1", data={})
    client = object()
    hass = SimpleNamespace(
        data={
            "entity_registry": Mock(async_get=lambda _e: reg_entry),
            DOMAIN: {"entry1": {"tokyo_gas": client}},
        },
        config_entries=Mock(async_get_entry=lambda _id: cfg),
        states=Mock(get=lambda _e: SimpleNamespace(state="tokyo_gas:entry1_electricity_usage")),
    )
    call = SimpleNamespace(hass=hass, data={"statistic": "sensor.gas", "delta_days": 3})
    with patch.object(mod, "_fetch_electricity_usages", new_callable=AsyncMock) as fetch:
        await mod.handle_service_fetch_electricity_usage(call)
        schedule = mod.create_schedule_handler_for_fetch_electricity_usage(hass, cfg, client)
        await schedule(datetime(2026, 12, 2))
    assert fetch.await_count == 2
    assert fetch.call_args_list[0].kwargs["delta_days"] == 3
    assert fetch.call_args_list[0].kwargs["report_issues"] is False
    assert fetch.call_args_list[1].kwargs["delta_days"] == 1
    assert fetch.call_args_list[1].kwargs["report_issues"] is True
