"""Tests for external statistic insertion and lookup."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest

from custom_component import statistics


async def test_insert_statistics_skips_empty_usages():
    """Empty usage lists do not query or insert statistics."""
    with patch.object(statistics, "get_last_statistics", new_callable=AsyncMock) as last:
        await statistics.insert_statistics(None, "stat", "Name", [], "kWh")
    last.assert_not_awaited()


async def test_insert_statistics_seeds_sum_and_metadata():
    """Existing cumulative sum seeds the new rows and preserves zero usage."""
    prior = {"sum": 8.0}
    usages = [
        {"date": datetime(2026, 12, 1), "usage": 0.0},
        {"date": datetime(2026, 12, 2), "usage": 2.5},
        {"date": datetime(2026, 12, 3), "usage": None},
    ]
    with (
        patch.object(
            statistics,
            "get_last_statistics",
            new_callable=AsyncMock,
            return_value=prior,
        ),
        patch.object(statistics, "async_add_external_statistics") as add,
    ):
        await statistics.insert_statistics(None, "stat", "Name", usages, "kWh")
    metadata = add.call_args.kwargs["metadata"]
    records = add.call_args.kwargs["statistics"]
    assert len(records) == 2
    assert records[0]["state"] == 0.0
    assert records[0]["sum"] == 8.0
    assert records[1]["sum"] == 10.5
    assert metadata["mean_type"] == statistics.StatisticMeanType.NONE
    assert metadata["unit_class"] == "energy"
    assert metadata["has_sum"] is True


def test_get_last_statistics_sync_handles_missing_engine():
    """Missing recorder engine raises instead of silently resetting sum."""
    recorder = Mock(engine=None)
    with patch.object(statistics, "get_instance", return_value=recorder):
        with pytest.raises(RuntimeError, match="not initialized"):
            getattr(statistics, "_get_last_statistics")(None, "stat")


@pytest.mark.parametrize(("row", "expected"), [((100.0, 2.0, 12.5), {
    "start_ts": 100.0,
    "state": 2.0,
    "sum": 12.5,
}), (None, None)])
def test_get_last_statistics_sync_maps_query_row(row, expected):
    """Query rows map to dicts and empty results return None."""
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = row
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = connection
    with patch.object(statistics, "get_instance", return_value=Mock(engine=engine)):
        result = getattr(statistics, "_get_last_statistics")(
            None, "stat", datetime(2026, 12, 1)
        )
    assert result == expected


async def test_get_last_statistics_runs_in_executor():
    """Async lookup delegates to recorder executor job."""
    recorder = Mock(async_add_executor_job=AsyncMock(return_value={"sum": 4.0}))
    with patch.object(statistics, "get_instance", return_value=recorder):
        result = await statistics.get_last_statistics(None, "stat")
    assert result == {"sum": 4.0}
    recorder.async_add_executor_job.assert_awaited_once()
