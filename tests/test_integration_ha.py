"""Smoke tests against Home Assistant's real config flow and recorder."""

# Home Assistant and its pytest plugin are intentionally absent from the local
# offline venv; these imports are inside skipped tests and resolve in CI.
# pylint: disable=import-error,import-outside-toplevel,too-many-locals,unused-argument

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HA_TESTS_AVAILABLE = importlib.util.find_spec(
    "pytest_homeassistant"
) is not None
pytestmark_ha = pytest.mark.skipif(
    not HA_TESTS_AVAILABLE,
    reason="pytest-homeassistant is not installed",
)
SCRAPER_URL = "http://scraper.local:8000"


def _hourly_rows(day: datetime, count: int, usage: float = 0.5) -> list[dict[str, object]]:
    """Build scraper response rows with the integration's ISO timestamp shape."""
    return [
        {"date": (day + timedelta(hours=hour)).isoformat(), "usage": usage}
        for hour in range(count)
    ]


@pytest.mark.asyncio
@pytestmark_ha
async def test_fresh_setup_wires_entry_sensor_and_service(
    aioclient_mock, enable_custom_integrations, hass
):
    """A successful user flow loads the config entry and exposes integration entities."""
    from homeassistant.config_entries import ConfigEntryState, SOURCE_USER

    from custom_components.tokyo_gas.const import DOMAIN

    aioclient_mock.post(f"{SCRAPER_URL}/login", status=204)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "domain": SCRAPER_URL,
            "api_token": "fake-token",
            "trigger_time": "14:00:00",
        },
    )
    await hass.async_block_till_done()

    assert result["type"] == "create_entry"
    entry = hass.config_entries.async_get_entry(result["result"].entry_id)
    assert entry is not None
    assert entry.state is ConfigEntryState.LOADED
    sensor_id = f"sensor.{entry.entry_id.lower()}_electricity_usage_stat_id"
    sensor_state = hass.states.get(sensor_id)
    assert sensor_state is not None
    assert sensor_state.state == f"{DOMAIN}:{entry.entry_id.lower()}_electricity_usage"
    assert hass.services.has_service(DOMAIN, "fetch_electricity_usage")


@pytest.mark.asyncio
@pytestmark_ha
async def test_duplicate_url_is_blocked_and_reconfigure_keeps_entry(
    aioclient_mock, enable_custom_integrations, hass
):
    """Normalized duplicate URLs abort while reconfiguration preserves entry identity."""
    from homeassistant.config_entries import ConfigEntryState, SOURCE_RECONFIGURE, SOURCE_USER
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.tokyo_gas.const import DOMAIN

    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="01LEGACYDUPLICATEENTRY0001",
        title="Legacy",
        unique_id=None,
        data={
            "domain": f"{SCRAPER_URL}/",
            "api_token": "old-token",
            "trigger_time": "14:00:00",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{SCRAPER_URL}/login", status=204)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    duplicate = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "domain": SCRAPER_URL,
            "api_token": "fake-token",
            "trigger_time": "14:00:00",
        },
    )
    assert duplicate["type"] == "abort"
    assert duplicate["reason"] == "already_configured"

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{SCRAPER_URL}/login", status=204)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    reconfigured = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "domain": SCRAPER_URL,
            "api_token": "new-fake-token",
            "trigger_time": "14:00:00",
        },
    )
    await hass.async_block_till_done()
    assert reconfigured["type"] == "abort"
    assert reconfigured["reason"] == "reconfigure_successful"
    assert entry.entry_id == "01LEGACYDUPLICATEENTRY0001"
    assert entry.data["api_token"] == "new-fake-token"
    assert entry.unique_id == SCRAPER_URL
    assert entry.state is ConfigEntryState.LOADED
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def _read_statistics(hass, statistic_id, start, end=None):
    """Read hourly recorder rows through Home Assistant's executor API."""
    from homeassistant.components.recorder.statistics import statistics_during_period

    return await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        start,
        end,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )


@pytest.mark.asyncio
@pytestmark_ha
async def test_service_writes_single_day_and_range_to_recorder(
    aioclient_mock, recorder_mock, hass, enable_custom_integrations, monkeypatch
):
    """Service calls write single-day and inclusive-range rows to SQLite recorder."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant.common import MockConfigEntry
    from pytest_homeassistant.components.recorder.common import (
        async_wait_recording_done,
    )

    from custom_components.tokyo_gas.const import DOMAIN
    from custom_components.tokyo_gas.util import get_statistic_id

    MockConfigEntry(
        domain=DOMAIN,
        data={"domain": SCRAPER_URL, "api_token": "fake-token", "trigger_time": "14:00:00"},
    ).add_to_hass(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fixed_now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(dt_util, "now", lambda: fixed_now)
    day = (fixed_now - timedelta(days=2)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    aioclient_mock.get(
        f"{SCRAPER_URL}/electricity-usages?date={day.date()}",
        json=_hourly_rows(day.replace(hour=0), 24),
    )
    sensor_id = f"sensor.{entry.entry_id.lower()}_electricity_usage_stat_id"
    statistic_id = get_statistic_id(entry.entry_id, "electricity_usage")
    await hass.services.async_call(
        DOMAIN,
        "fetch_electricity_usage",
        {"statistic": sensor_id, "delta_days": 2},
        blocking=True,
    )
    await async_wait_recording_done(hass)
    day_rows = (
        await _read_statistics(hass, statistic_id, day - timedelta(hours=1))
    )[statistic_id]
    assert len(day_rows) == 24
    assert day_rows[-1]["sum"] == pytest.approx(12.0)

    start = (fixed_now - timedelta(days=4)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = (fixed_now - timedelta(days=3)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    aioclient_mock.get(
        f"{SCRAPER_URL}/electricity-usages?start_date={start.date()}&end_date={end.date()}",
        json=_hourly_rows(start.replace(hour=0), 48),
    )
    await hass.services.async_call(
        DOMAIN,
        "fetch_electricity_usage",
        {"statistic": sensor_id, "delta_days": 4, "end_delta_days": 3},
        blocking=True,
    )
    await async_wait_recording_done(hass)
    all_rows = (
        await _read_statistics(hass, statistic_id, start - timedelta(hours=1))
    )[statistic_id]
    assert len(all_rows) == 72
    assert all_rows[-1]["sum"] == pytest.approx(36.0)


@pytest.mark.asyncio
@pytestmark_ha
async def test_legacy_migration_rebases_later_cumulative_sums(
    aioclient_mock, recorder_mock, hass, enable_custom_integrations, monkeypatch
):
    """Legacy entry migration strips retired credentials and rebases sums on backfill."""
    from homeassistant.components.recorder.models import (
        StatisticData,
        StatisticMeanType,
        StatisticMetaData,
    )
    from homeassistant.components.recorder.statistics import async_add_external_statistics
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant.common import MockConfigEntry
    from pytest_homeassistant.components.recorder.common import (
        async_wait_recording_done,
    )

    from custom_components.tokyo_gas.const import DOMAIN
    from custom_components.tokyo_gas.util import get_statistic_id

    entry_id = "01LEGACYV1MIGRATIONTEST001"
    statistic_id = get_statistic_id(entry_id, "electricity_usage")
    fixed_now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(dt_util, "now", lambda: fixed_now)
    seeded_day = (fixed_now - timedelta(days=2)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    seed_rows = [
        StatisticData(
            start=seeded_day + timedelta(hours=hour),
            state=0.5,
            sum=(hour + 1) * 0.5,
        )
        for hour in range(24)
    ]
    metadata = StatisticMetaData(
        has_sum=True,
        mean_type=StatisticMeanType.NONE,
        name="Electricity Usage (Tokyo Gas)",
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class="energy",
        unit_of_measurement="kWh",
    )
    async_add_external_statistics(hass, metadata, seed_rows)
    await async_wait_recording_done(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=entry_id,
        version=1,
        minor_version=1,
        title="legacy@example.invalid",
        unique_id=None,
        data={
            "domain": SCRAPER_URL,
            "username": "legacy@example.invalid",
            "password": "fake-password",
            "customer_number": "0000000000",
            "trigger_time": "14:00:00",
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.version == 2
    assert entry.title == "Tokyo Gas"
    assert entry.entry_id == entry_id
    assert not {"username", "password", "customer_number"}.intersection(entry.data)

    earlier_day = (fixed_now - timedelta(days=4)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    aioclient_mock.get(
        f"{SCRAPER_URL}/electricity-usages?date={earlier_day.date()}",
        json=_hourly_rows(earlier_day, 24, usage=14.3 / 24),
    )
    sensor_id = f"sensor.{entry.entry_id.lower()}_electricity_usage_stat_id"
    await hass.services.async_call(
        DOMAIN,
        "fetch_electricity_usage",
        {"statistic": sensor_id, "delta_days": 4},
        blocking=True,
    )
    await async_wait_recording_done(hass)
    rows = (
        await _read_statistics(hass, statistic_id, earlier_day - timedelta(hours=1))
    )[statistic_id]
    assert len(rows) == 48
    assert rows[23]["sum"] == pytest.approx(14.3)
    assert rows[-1]["sum"] == pytest.approx(26.3)


@pytest.mark.asyncio
@pytestmark_ha
async def test_scheduled_fetch_creates_and_clears_repair_issue(
    aioclient_mock, recorder_mock, hass, enable_custom_integrations, monkeypatch
):
    """A failed scheduled fetch creates a repair issue and valid data clears it."""
    from homeassistant.helpers.issue_registry import async_get as async_get_issue_registry
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant.common import MockConfigEntry

    from custom_components.tokyo_gas.const import DOMAIN, STAT_ELECTRICITY_USAGE
    from custom_components.tokyo_gas.fetch_electricity_usage import (
        create_schedule_handler_for_fetch_electricity_usage,
    )
    from custom_components.tokyo_gas.util import get_statistic_id

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"domain": SCRAPER_URL, "api_token": "fake-token", "trigger_time": "14:00:00"},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fixed_now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(dt_util, "now", lambda: fixed_now)
    client = hass.data[DOMAIN][entry.entry_id]["tokyo_gas"]
    handler = create_schedule_handler_for_fetch_electricity_usage(hass, entry, client)
    day = (fixed_now - timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    url = f"{SCRAPER_URL}/electricity-usages?date={day.date()}"
    aioclient_mock.get(url, status=502)
    await handler(fixed_now)
    issue_registry = async_get_issue_registry(hass)
    issue_key = (DOMAIN, get_statistic_id(entry.entry_id, STAT_ELECTRICITY_USAGE))
    assert issue_key in issue_registry.issues
    assert issue_registry.issues[issue_key].translation_placeholders == {
        "error": "Scraper returned HTTP 502"
    }

    aioclient_mock.clear_requests()
    aioclient_mock.get(url, json=_hourly_rows(day, 24))
    await handler(fixed_now)
    assert issue_key not in issue_registry.issues


def test_packaging_versions_and_brand_pngs_are_consistent():
    """Brand assets are PNGs and all published package versions agree."""
    root = Path(__file__).resolve().parents[1]
    brand = root / "custom_components/tokyo_gas/brand"
    signature = b"\x89PNG\r\n\x1a\n"
    for name in ("icon.png", "icon@2x.png", "logo.png"):
        assert (brand / name).read_bytes().startswith(signature)

    manifest = json.loads((root / "custom_components/tokyo_gas/manifest.json").read_text())
    addon_config = (root / "addon/config.yaml").read_text()
    addon_package = json.loads((root / "addon/package.json").read_text())
    addon_lock = json.loads((root / "addon/package-lock.json").read_text())
    addon_version = next(
        line.split(":", 1)[1].strip().strip('"\'')
        for line in addon_config.splitlines()
        if line.strip().startswith("version:")
    )
    versions = {
        manifest["version"],
        addon_version,
        addon_package["version"],
        addon_lock["version"],
        addon_lock["packages"][""]["version"],
    }
    assert len(versions) == 1
