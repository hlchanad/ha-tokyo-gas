# Changelog

## 1.0.2 (2027-01-02)

### Changed
- Version bump to stay synchronized with integration `1.0.2` (which surfaces scraper error details in Home Assistant Repair issues, #21).

## 1.0.1 (2026-12-29)

### Added
- Configured prebuilt multi-arch GHCR image (`ghcr.io/hlchanad/ha-tokyo-gas-scraper`) so HAOS pulls images instead of building on-device.

### Fixed
- Gracefully close Fastify on `SIGTERM` / `SIGINT` to avoid `SIGKILL` (`exit code 137`) on container stop.

## 1.0.0 (2026-12-29)

First major release consolidating all add-on changes since `0.0.8`.

### Added
- Support for multi-day inclusive date-range backfills (`start_date` and `end_date`, up to 90 days) reusing a single Tokyo Gas login session (#10).
- Optional bearer token authentication (`api_token` / `TOKYO_GAS_API_TOKEN`) (#2).
- Add-on store repository metadata and Vitest test coverage (#5, #11).

### Changed
- Reads credentials from Supervisor-managed `/data/options.json` or standalone Docker environment variables (`TOKYO_GAS_USERNAME`, `TOKYO_GAS_PASSWORD`, `TOKYO_GAS_API_TOKEN`, `PORT`, `LOG_LEVEL`) (#2, #3).
- Stopped publishing host port `8000` by default in the HAOS add-on (#2) and `docker-compose.yml` (#3).
- Added scrape mutex and reliable Playwright browser cleanup (#3).
- Replaced deprecated `npm ci --production` with `npm ci --omit=dev` in `Dockerfile` (#15).

### Fixed
- Accept empty `POST /login` bodies without returning HTTP 415 (#4).
- Resolved `npm audit` findings (#8).
- Navigate back to the hourly electricity usage view before scraping each date during multi-day range backfills (#12).
- Replaced blank `ARG BUILD_FROM` in `Dockerfile` with pinned multi-arch `ghcr.io/home-assistant/base:3.24` so Supervisor builds succeed without deprecated `build.yaml` (#16).
