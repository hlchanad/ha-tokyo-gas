"""Tests for external statistic insertion, backfill, and recorder API lookup."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.tokyo_gas import statistics


async def test_insert_statistics_skips_empty_or_all_null_usages():
    """Empty or all-null usage lists skip recorder queries and writes."""
    with patch.object(statistics, "get_last_statistics", new_callable=AsyncMock) as last:
        await statistics.insert_statistics(None, "stat", "Name", [], "kWh")
        await statistics.insert_statistics(
            None,
            "stat",
            "Name",
            [{"date": datetime(2026, 12, 1, tzinfo=timezone.utc), "usage": None}],
            "kWh",
        )
    last.assert_not_awaited()


async def test_insert_statistics_recalculates_forward_sums_and_preserves_zero():
    """Backfilling an earlier day merges existing rows and recalculates later sums."""
    day1 = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    day2 = datetime(2026, 12, 2, 0, tzinfo=timezone.utc)
    day3 = datetime(2026, 12, 3, 0, tzinfo=timezone.utc)
    recorder = Mock(
        async_add_executor_job=AsyncMock(
            return_value=[
                {"start": day1.timestamp(), "state": 99.0, "sum": 107.0},
                {"start": day3.timestamp(), "state": 4.0, "sum": 111.0},
            ]
        )
    )
    usages = [
        {"date": day2, "usage": 2.5},
        {"date": day1, "usage": 0.0},
        {"date": day3, "usage": None},
    ]
    with (
        patch.object(statistics, "get_instance", return_value=recorder),
        patch.object(
            statistics,
            "get_last_statistics",
            new_callable=AsyncMock,
            return_value={"sum": 8.0},
        ),
        patch.object(statistics, "async_add_external_statistics") as add,
    ):
        await statistics.insert_statistics(None, "stat", "Name", usages, "kWh")

    metadata = add.call_args.kwargs["metadata"]
    records = add.call_args.kwargs["statistics"]
    assert [(r["start"], r["state"], r["sum"]) for r in records] == [
        (day1, 0.0, 8.0),
        (day2, 2.5, 10.5),
        (day3, 4.0, 14.5),
    ]
    assert metadata["mean_type"] == statistics.StatisticMeanType.NONE
    assert metadata["unit_class"] == "energy"
    assert metadata["has_sum"] is True


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([{"start": 100.0, "state": 2.0, "sum": 12.5}], {
            "start_ts": 100.0,
            "state": 2.0,
            "sum": 12.5,
        }),
        ([], None),
    ],
)
def test_get_last_statistics_sync_without_date_uses_recorder_api(rows, expected):
    """Lookup without a date queries the latest row via recorder get_last_statistics."""
    with patch.object(
        statistics,
        "recorder_get_last_statistics",
        return_value={"stat": rows},
    ) as rec_last:
        result = getattr(statistics, "_get_last_statistics")(None, "stat")
    assert result == expected
    rec_last.assert_called_once()


def test_get_last_statistics_sync_with_date_filters_strictly_before():
    """Lookup with a date uses statistics_during_period and ignores rows at target."""
    target = datetime(2026, 12, 2, 0, tzinfo=timezone.utc)
    prior_ts = datetime(2026, 12, 1, 0, tzinfo=timezone.utc).timestamp()
    rows = [
        {"start": prior_ts, "state": 3.0, "sum": 9.0},
        {"start": target.timestamp(), "state": 5.0, "sum": 14.0},
    ]
    with patch.object(
        statistics,
        "statistics_during_period",
        return_value={"stat": rows},
    ) as period:
        result = getattr(statistics, "_get_last_statistics")(None, "stat", target)
    assert result == {"start_ts": prior_ts, "state": 3.0, "sum": 9.0}
    period.assert_called_once()


def test_get_statistics_from_queries_period_from_start():
    """Forward-sum helper queries statistics_during_period from the given timestamp."""
    start = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    rows = [{"start": start.timestamp(), "state": 1.0, "sum": 1.0}]
    with patch.object(
        statistics,
        "statistics_during_period",
        return_value={"stat": rows},
    ) as period:
        result = getattr(statistics, "_get_statistics_from")(None, "stat", start)
    assert result == rows
    assert period.call_args.kwargs["end_time"] is None


async def test_get_last_statistics_runs_in_executor():
    """Async lookup delegates to recorder executor job."""
    recorder = Mock(async_add_executor_job=AsyncMock(return_value={"sum": 4.0}))
    with patch.object(statistics, "get_instance", return_value=recorder):
        result = await statistics.get_last_statistics(None, "stat")
    assert result == {"sum": 4.0}
    recorder.async_add_executor_job.assert_awaited_once()
