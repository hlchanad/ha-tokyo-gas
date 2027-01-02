"""Tests for service and schedule electricity usage fetching."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.tokyo_gas import fetch_electricity_usage as mod
from custom_components.tokyo_gas.const import DOMAIN


async def test_fetch_creates_issue_when_scheduled_api_or_data_fails():
    """Scheduled runs create an error issue for None API results or all-null rows."""
    meta = mod.StatisticMeta(id="tokyo_gas:abc_electricity_usage", name="Gas")
    cases = [
        (
            None,
            "Scraper returned HTTP 502",
            "electricity_usage_error_api_fetch_failure",
            {"error": "Scraper returned HTTP 502"},
        ),
        (
            None,
            None,
            "electricity_usage_error_api_fetch_failure",
            {"error": "Unknown error"},
        ),
        (
            [{"date": datetime(2026, 12, 1), "usage": None}],
            None,
            "electricity_usage_error_no_usage_data",
            None,
        ),
    ]
    for payload, last_error, expected_key, expected_placeholders in cases:
        client = SimpleNamespace(
            fetch_electricity_usage=AsyncMock(return_value=payload),
            last_error=last_error,
        )
        with (
            patch.object(mod, "async_get_clientsession", return_value=None),
            patch.object(mod, "async_create_issue") as create_issue,
            patch.object(mod, "async_delete_issue") as delete_issue,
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
        assert create_issue.call_args.kwargs["translation_key"] == expected_key
        assert (
            create_issue.call_args.kwargs["translation_placeholders"]
            == expected_placeholders
        )
        delete_issue.assert_not_called()
        insert.assert_not_awaited()


async def test_fetch_handles_insert_statistics_exception():
    """Insert errors create a Repair issue on scheduled runs and re-raise manually."""
    rows = [{"date": datetime(2026, 12, 1), "usage": 5.5}]
    client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=rows))
    meta = mod.StatisticMeta(id="stat", name="Gas")

    with (
        patch.object(mod, "async_get_clientsession", return_value=None),
        patch.object(mod, "async_create_issue") as create_issue,
        patch.object(mod, "async_delete_issue") as delete_issue,
        patch.object(
            mod,
            "insert_statistics",
            new_callable=AsyncMock,
            side_effect=RuntimeError("boom"),
        ),
    ):
        await getattr(mod, "_fetch_electricity_usages")(
            None, client, meta, 1, report_issues=True
        )
    create_issue.assert_called_once()
    assert (
        create_issue.call_args.kwargs["translation_key"]
        == "electricity_usage_error_insert_failure"
    )
    delete_issue.assert_not_called()

    with (
        patch.object(mod, "async_get_clientsession", return_value=None),
        patch.object(mod, "async_create_issue") as create_issue,
        patch.object(mod, "async_delete_issue") as delete_issue,
        patch.object(
            mod,
            "insert_statistics",
            new_callable=AsyncMock,
            side_effect=RuntimeError("boom"),
        ),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            await getattr(mod, "_fetch_electricity_usages")(
                None, client, meta, 1, report_issues=False
            )
    create_issue.assert_not_called()
    delete_issue.assert_not_called()


async def test_fetch_skips_when_manual_none_or_all_null():
    """Manual failures and all-null payloads skip insertion without issues."""
    meta = mod.StatisticMeta(id="stat", name="Gas")
    for payload in [None, [{"date": datetime(2026, 12, 1), "usage": None}]]:
        client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=payload))
        with (
            patch.object(mod, "async_get_clientsession", return_value=None),
            patch.object(mod, "async_create_issue") as create_issue,
            patch.object(mod, "async_delete_issue") as delete_issue,
            patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
        ):
            await getattr(mod, "_fetch_electricity_usages")(
                None, client, meta, 2, report_issues=False
            )
        create_issue.assert_not_called()
        delete_issue.assert_not_called()
        insert.assert_not_awaited()


async def test_fetch_inserts_non_empty_usage_rows_and_clears_issue():
    """Valid zero and positive usage rows insert and auto-clear any repair issue."""
    for rows in [
        [{"date": datetime(2026, 12, 1), "usage": 0.0}],
        [{"date": datetime(2026, 12, 1), "usage": 5.5}],
    ]:
        client = SimpleNamespace(fetch_electricity_usage=AsyncMock(return_value=rows))
        meta = mod.StatisticMeta(id="stat", name="Gas")
        with (
            patch.object(mod, "async_get_clientsession", return_value=None),
            patch.object(mod, "async_delete_issue") as delete_issue,
            patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
        ):
            await getattr(mod, "_fetch_electricity_usages")(None, client, meta, 1)
        insert.assert_awaited_once()
        delete_issue.assert_called_once_with(hass=None, domain=DOMAIN, issue_id="stat")


async def test_service_handler_validates_missing_dependencies():
    """Service handler fails fast on invalid range or missing HA dependencies."""
    base_data = {"statistic": "sensor.gas", "delta_days": 1}

    bad_range = SimpleNamespace(
        hass=SimpleNamespace(),
        data={"statistic": "sensor.gas", "delta_days": 2, "end_delta_days": 5},
    )
    with pytest.raises(ValueError, match="end_delta_days"):
        await mod.handle_service_fetch_electricity_usage(bad_range)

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
    """Service handler uses single range call for multi-day and single-day helper otherwise."""
    reg_entry = SimpleNamespace(config_entry_id="entry1")
    cfg = SimpleNamespace(entry_id="entry1", data={})
    rows = [{"date": datetime(2026, 12, 1), "usage": 4.2}]
    client = SimpleNamespace(fetch_electricity_usage_range=AsyncMock(return_value=rows))
    hass = SimpleNamespace(
        data={
            "entity_registry": Mock(async_get=lambda _e: reg_entry),
            DOMAIN: {"entry1": {"tokyo_gas": client}},
        },
        config_entries=Mock(async_get_entry=lambda _id: cfg),
        states=Mock(get=lambda _e: SimpleNamespace(state="tokyo_gas:entry1_electricity_usage")),
    )
    range_call = SimpleNamespace(
        hass=hass,
        data={"statistic": "sensor.gas", "delta_days": 3, "end_delta_days": 1},
    )
    single_call = SimpleNamespace(
        hass=hass,
        data={"statistic": "sensor.gas", "delta_days": 2},
    )
    with (
        patch.object(mod, "async_get_clientsession", return_value=None),
        patch.object(mod, "async_delete_issue") as delete_issue,
        patch.object(mod, "insert_statistics", new_callable=AsyncMock) as insert,
        patch.object(mod, "_fetch_electricity_usages", new_callable=AsyncMock) as fetch,
    ):
        await mod.handle_service_fetch_electricity_usage(range_call)
        await mod.handle_service_fetch_electricity_usage(single_call)
        schedule = mod.create_schedule_handler_for_fetch_electricity_usage(hass, cfg, client)
        await schedule(datetime(2026, 12, 2))
    client.fetch_electricity_usage_range.assert_awaited_once()
    call_kwargs = client.fetch_electricity_usage_range.call_args.kwargs
    assert (call_kwargs["end_date"].date() - call_kwargs["start_date"].date()).days == 2
    insert.assert_awaited_once()
    delete_issue.assert_called_once_with(
        hass=hass, domain=DOMAIN, issue_id="tokyo_gas:entry1_electricity_usage"
    )
    assert [call.kwargs["delta_days"] for call in fetch.call_args_list] == [2, 1]
    assert [call.kwargs["report_issues"] for call in fetch.call_args_list] == [False, True]
