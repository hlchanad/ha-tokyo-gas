"""Util methods for wrapping HA statistics related logic"""

import logging
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any, List, Optional

from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics as recorder_get_last_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.recorder import get_instance

from .const import DOMAIN
from .tokyo_gas import Usage

_LOGGER = logging.getLogger(__name__)
_EPOCH_UTC = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _row_to_summary(row: Mapping[str, Any]) -> dict[str, Any]:
    """Convert a recorder statistics row into the integration summary shape."""
    return {
        "start_ts": row["start"],
        "state": row.get("state"),
        "sum": row.get("sum"),
    }


def _get_last_statistics(
        hass: HomeAssistant,
        statistic_id: str,
        date: Optional[datetime] = None,
) -> dict[str, Any] | None:
    """Query HA recorder API for the last statistic record strictly before `date`."""
    if date is None:
        rows = recorder_get_last_statistics(
            hass, 1, statistic_id, True, {"state", "sum"}
        ).get(statistic_id, [])
        return _row_to_summary(rows[-1]) if rows else None

    target_utc = date.astimezone(timezone.utc)
    target_ts = target_utc.timestamp()
    rows = statistics_during_period(
        hass,
        start_time=_EPOCH_UTC,
        end_time=target_utc,
        statistic_ids={statistic_id},
        period="hour",
        units=None,
        types={"state", "sum"},
    ).get(statistic_id, [])
    prior_rows = [row for row in rows if row["start"] < target_ts]
    return _row_to_summary(prior_rows[-1]) if prior_rows else None


def _get_statistics_from(
        hass: HomeAssistant,
        statistic_id: str,
        start_time: datetime,
) -> Sequence[Mapping[str, Any]]:
    """Query HA recorder API for existing statistic rows at or after `start_time`."""
    return statistics_during_period(
        hass,
        start_time=start_time.astimezone(timezone.utc),
        end_time=None,
        statistic_ids={statistic_id},
        period="hour",
        units=None,
        types={"state", "sum"},
    ).get(statistic_id, [])


async def get_last_statistics(
        hass: HomeAssistant,
        statistic_id: str,
        date: Optional[datetime] = None,
) -> dict[str, Any] | None:
    """Return the last statistics of a specific statistic_id."""
    return await get_instance(hass).async_add_executor_job(
        _get_last_statistics,
        hass,
        statistic_id,
        date,
    )


def _build_statistic_rows(
        existing_rows: Sequence[Mapping[str, Any]],
        new_usages: list[Usage],
        base_sum: float,
) -> list[StatisticData]:
    """Merge existing rows with new usages and recompute cumulative sums."""
    merged_states: dict[datetime, float] = {}
    for row in existing_rows:
        state = row.get("state")
        if state is not None:
            merged_states[datetime.fromtimestamp(row["start"], tz=timezone.utc)] = float(state)
    for usage in new_usages:
        merged_states[usage["date"].astimezone(timezone.utc)] = float(usage["usage"])

    cumulative_sum = base_sum
    stats: list[StatisticData] = []
    for start in sorted(merged_states):
        usage_value = merged_states[start]
        cumulative_sum += usage_value
        stats.append(StatisticData(start=start, state=usage_value, sum=cumulative_sum))
    return stats


async def insert_statistics(
        hass: HomeAssistant,
        statistic_id: str,
        name: str,
        usages: List[Usage],
        unit_of_measurement: str,
) -> None:
    """Insert usage records and recalculate cumulative sums for any later rows."""
    valid_usages = [usage for usage in usages if usage["usage"] is not None]
    if not valid_usages:
        _LOGGER.debug("No non-null data in `usages`, skipping the process")
        return

    sorted_usages = sorted(valid_usages, key=lambda usage: usage["date"].astimezone(timezone.utc))
    first_start = sorted_usages[0]["date"].astimezone(timezone.utc)
    last_stat = await get_last_statistics(hass, statistic_id, first_start)
    existing_rows = await get_instance(hass).async_add_executor_job(
        _get_statistics_from,
        hass,
        statistic_id,
        first_start,
    )
    base_sum = 0.0 if not last_stat or last_stat["sum"] is None else float(last_stat["sum"])
    stats = _build_statistic_rows(existing_rows, sorted_usages, base_sum)

    _LOGGER.debug(
        "first datetime: %s, last_stat: %s, base_sum: %s, merged_rows: %s",
        first_start,
        last_stat,
        base_sum,
        len(stats),
    )

    async_add_external_statistics(
        hass,
        metadata=StatisticMetaData(
            source=DOMAIN,
            statistic_id=statistic_id,
            name=name,
            unit_of_measurement=unit_of_measurement,
            unit_class="energy",
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
        ),
        statistics=stats,
    )
