"""Main logic flow for fetching and inserting electricity usages"""

import logging
from datetime import datetime, timedelta
from typing import TypedDict

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_registry import RegistryEntry
from homeassistant.helpers.issue_registry import (
    IssueSeverity,
    async_create_issue,
    async_delete_issue,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STAT_ELECTRICITY_USAGE
from .statistics import insert_statistics
from .tokyo_gas import TokyoGas, Usage
from .util import get_statistic_id, get_statistic_name_for_electricity_usage

_LOGGER = logging.getLogger(__name__)


class StatisticMeta(TypedDict):
    """TypedDict for statistic meta data"""
    id: str
    name: str


def _report_fetch_issue(
        hass: HomeAssistant,
        statistic_meta: StatisticMeta,
        translation_key: str,
        translation_placeholders: dict[str, str] | None = None,
) -> None:
    """Create a persistent Home Assistant Repair issue for a failed fetch."""
    async_create_issue(
        hass=hass,
        domain=DOMAIN,
        issue_id=statistic_meta["id"],
        is_fixable=False,
        is_persistent=True,
        severity=IssueSeverity.ERROR,
        translation_key=translation_key,
        translation_placeholders=translation_placeholders,
    )


# pylint: disable=too-many-arguments
async def _apply_usage_results(
        hass: HomeAssistant,
        statistic_meta: StatisticMeta,
        usages: list[Usage] | None,
        label: str,
        *,
        report_issues: bool = False,
        error_detail: str | None = None,
) -> None:
    """Validate, insert, and manage Repair issues for fetched usage rows."""
    if usages is None:
        # usages will be None if fail to fetch API
        if report_issues:
            _report_fetch_issue(
                hass,
                statistic_meta,
                "electricity_usage_error_api_fetch_failure",
                translation_placeholders={"error": error_detail or "Unknown error"},
            )
        else:
            _LOGGER.info("Skip inserting statistics because no data are scrapped")

        return

    is_any_non_null_usage = any(record["usage"] is not None for record in usages)
    if not is_any_non_null_usage:
        if report_issues:
            _report_fetch_issue(
                hass,
                statistic_meta,
                "electricity_usage_error_no_usage_data",
            )
        _LOGGER.info("Skip inserting statistics because all usage are null")
        return

    try:
        await insert_statistics(
            hass=hass,
            statistic_id=statistic_meta["id"],
            name=statistic_meta["name"],
            usages=usages,
            unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )
    except Exception as error:
        _LOGGER.error(
            "Failed to insert statistics for %s (%s)",
            label,
            type(error).__name__,
        )
        if report_issues:
            _report_fetch_issue(
                hass,
                statistic_meta,
                "electricity_usage_error_insert_failure",
            )
            return
        raise

    async_delete_issue(hass=hass, domain=DOMAIN, issue_id=statistic_meta["id"])

    _LOGGER.info("added historical data for %s", label)


async def _fetch_electricity_usages(
        hass: HomeAssistant,
        tokyo_gas: TokyoGas,
        statistic_meta: StatisticMeta,
        delta_days: int,
        report_issues: bool = False
):
    """Main logic for fetching and inserting historical electricity usages"""

    date = dt_util.now() - timedelta(days=delta_days)

    usages = await tokyo_gas.fetch_electricity_usage(
        session=async_get_clientsession(hass),
        date=date,
    )

    await _apply_usage_results(
        hass=hass,
        statistic_meta=statistic_meta,
        usages=usages,
        label=str(date.date()),
        report_issues=report_issues,
        error_detail=getattr(tokyo_gas, "last_error", None),
    )


async def handle_service_fetch_electricity_usage(call: ServiceCall):
    """Handle the service action call."""

    # Service Call args
    entity_id = call.data["statistic"]
    delta_days = int(call.data["delta_days"])
    end_delta_days = (
        delta_days
        if call.data.get("end_delta_days") is None
        else int(call.data["end_delta_days"])
    )
    if end_delta_days < 1 or delta_days < end_delta_days:
        raise ValueError("end_delta_days must be between 1 and delta_days")

    # Get config_entry from hass
    entry: RegistryEntry | None = call.hass.data["entity_registry"].async_get(entity_id)
    if not entry or not entry.config_entry_id:
        raise TypeError(
            "Failed to find the entry data in TokyoGas integration. "
            "Please make sure the entity is from TokyoGas integration"
        )

    # Prepare variables for fetching electricity usages
    config_entry = call.hass.config_entries.async_get_entry(entry.config_entry_id)
    if config_entry is None:
        raise ValueError("Failed to find config entry for TokyoGas integration")
    domain_data = call.hass.data.get(DOMAIN)
    if not domain_data or entry.config_entry_id not in domain_data:
        raise ValueError("TokyoGas integration is not initialized for this entry")
    state = call.hass.states.get(entity_id)
    if state is None:
        raise ValueError(f"Entity state not found for {entity_id}")
    tokyo_gas = domain_data[entry.config_entry_id]["tokyo_gas"]
    statistic_id = state.state
    meta = StatisticMeta(
        id=statistic_id,
        name=get_statistic_name_for_electricity_usage(config_entry),
    )

    if delta_days > end_delta_days:
        now = dt_util.now()
        start_date = now - timedelta(days=delta_days)
        end_date = now - timedelta(days=end_delta_days)
        await _apply_usage_results(
            hass=call.hass,
            statistic_meta=meta,
            usages=await tokyo_gas.fetch_electricity_usage_range(
                session=async_get_clientsession(call.hass),
                start_date=start_date,
                end_date=end_date,
            ),
            label=f"{start_date.date()} to {end_date.date()}",
            report_issues=False,
        )
    else:
        await _fetch_electricity_usages(
            hass=call.hass,
            tokyo_gas=tokyo_gas,
            statistic_meta=meta,
            delta_days=delta_days,
            report_issues=False,
        )


def create_schedule_handler_for_fetch_electricity_usage(
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        tokyo_gas: TokyoGas,
):
    """Create a handler for the hass scheduler"""

    # pylint: disable=unused-argument
    async def handle_scheduler_fetch_electricity_usage(now: datetime):
        """Handle the hass scheduler call"""

        await _fetch_electricity_usages(
            hass=hass,
            tokyo_gas=tokyo_gas,
            statistic_meta=StatisticMeta(
                id=get_statistic_id(config_entry.entry_id, STAT_ELECTRICITY_USAGE),
                name=get_statistic_name_for_electricity_usage(config_entry)
            ),
            delta_days=1,
            report_issues=True,
        )

    return handle_scheduler_fetch_electricity_usage
