# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.2] - 2027-01-02

### Changed
- Surfaced the underlying scraper error (HTTP status, `Request timed out`, or exception type) in the Home Assistant Repair issue notification (`electricity_usage_error_api_fetch_failure`) in both English and Japanese translations while keeping the `tokyo_gas.fetch_electricity_usage` backfill hint (#21).

## [1.0.1] - 2026-12-29

### Added
- Automated multi-arch (`linux/amd64`, `linux/arm64`) GitHub Container Registry image publishing (`.github/workflows/docker-publish.yml`) on `v*` release tags and configured `image: ghcr.io/hlchanad/ha-tokyo-gas-scraper` in `addon/config.yaml` so HAOS pulls prebuilt images instead of building locally.

### Fixed
- Handled `SIGTERM` and `SIGINT` gracefully in `addon/src/index.ts` so container stops exit cleanly instead of hitting the stop timeout (`exit code 137`).

## [1.0.0] - 2026-12-29

First major release consolidating all changes since the legacy pre-1.0 versions (integration `0.0.0`, add-on `0.0.8`) (PRs #1–#17).

### Added
- HACS repository layout (`custom_components/tokyo_gas/`, `hacs.json`), add-on store metadata (`repository.yaml`), and ISC `LICENSE` (#8, #11).
- Local brand icons (`custom_components/tokyo_gas/brand/icon.png` and `logo.png`) and duplicate scraper URL entry prevention in setup and Reconfigure (#13).
- `documentation` and `issue_tracker` metadata in `custom_components/tokyo_gas/manifest.json` (#15).
- Single-login date-range backfill support (`end_delta_days`, up to 90 days inclusive) across the integration and scraper add-on (#7, #10).
- Optional bearer token authentication (`api_token` / `TOKYO_GAS_API_TOKEN`) between the integration and scraper (#2).
- Reconfigure flow in Home Assistant to update URL, bearer token, scheduled time, or label without recreating the config entry (#2).
- Persistent Home Assistant Repair issues for all scheduled fetch, empty/all-null usage, and statistics insertion failures, with auto-clear on the next successful import (#7, #9).
- Automated Vitest (`addon/__tests__/`) and pytest (`tests/`) suites with lint, typecheck, 80% coverage gates, and sticky PR coverage comments in GitHub Actions (#5).
- Real Home Assistant happy-path smoke tests (`tests/test_integration_ha.py`) running in CI via `pytest-homeassistant` against a temporary SQLite recorder and mocked HTTP responses, plus test counts and real-HA status in the sticky PR coverage comment (#14).
- Project and add-on changelogs (`CHANGELOG.md`, `addon/CHANGELOG.md`) (#15).

### Changed
- Moved Tokyo Gas credentials out of the Home Assistant integration into the HAOS add-on configuration or standalone Docker environment variables, with automatic `v1 -> v2` config entry migration (#2, #3).
- Switched statistics lookups to the Home Assistant Recorder API and automatically recalculated later cumulative sums after backfills (#7).
- Stopped publishing host port `8000` by default in both the HAOS add-on (#2) and `docker-compose.yml` (#3); Home Assistant connects over the internal network (`http://<hostname>:8000` for custom add-on repo installs, or `http://local-tokyo-gas-scraper:8000` for local add-on and Docker Compose installs).
- Audited and updated `README.md` (custom-repo vs local add-on hostnames, repo-relative paths, add-on options, Compose `BUILD_FROM`, migration/Reconfigure, and Repair auto-clear), expanded `.gitignore`, and switched `addon/Dockerfile` from deprecated `npm ci --production` to `npm ci --omit=dev` (#15).

### Fixed
- `StatisticMetaData` compatibility for Home Assistant Core 2026.11+ (`mean_type` and `unit_class`) (#1).
- Accepted empty `POST /login` bodies and sent `json={}` from the integration to avoid Fastify HTTP 415 errors (#4).
- Added scrape serialization mutex and ensured browser cleanup on completion/errors (#3).
- Resolved Home Assistant 2027 `entity_id` warnings, preserved zero-usage hours, and hardened setup edge cases (#6).
- Navigated back to the hourly electricity usage page for each date during multi-day range backfills in the scraper add-on (#12).
- Replaced blank `ARG BUILD_FROM` in `addon/Dockerfile` with the pinned multi-arch `ghcr.io/home-assistant/base:3.24` image so Home Assistant Supervisor builds succeed on both `amd64` and `aarch64` without deprecated `build.yaml` (#16).
- Re-rendered `custom_components/tokyo_gas/brand/icon.png` at `256×256`, added `icon@2x.png` (`512×512`), and set `hacs.json` minimum Home Assistant version to `2026.11.0` (#17).
