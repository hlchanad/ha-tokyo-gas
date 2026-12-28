"""Tests for external statistic insertion."""

from datetime import datetime
from unittest.mock import AsyncMock, patch

from custom_component import statistics


async def test_insert_statistics_skips_empty_usages():
    """Empty usage lists do not query or insert statistics."""
    with patch.object(statistics, "get_last_statistics", new_callable=AsyncMock) as last:
        await statistics.insert_statistics(None, "stat", "Name", [], "kWh")
    last.assert_not_awaited()


async def test_insert_statistics_seeds_sum_and_metadata():
    """Existing cumulative sum seeds the new rows and metadata is complete."""
    prior = {"sum": 8.0}
    usages = [{"date": datetime(2026, 12, 1), "usage": 2.5}]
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
    assert records[0]["sum"] == 10.5
    assert metadata["mean_type"] == statistics.StatisticMeanType.NONE
    assert metadata["unit_class"] == "energy"
    assert metadata["has_sum"] is True
