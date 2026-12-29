# TokyoGas Scraper for Home Assistant

Scrape hourly electricity usage data from TokyoGas daily (at 14:00 by default)
and import it into Home Assistant Energy Dashboard statistics via a companion
scraper add-on (or standalone Docker container) and custom integration.

![energy-dashboard](assets/energy-dashboard.png)
![tokyo-gas-dashboard](assets/tokyo-gas-dashboard.png)

## Installation

### Add-on (Home Assistant OS)

#### Option A: Custom Add-on Repository (recommended)

1. Open **Settings → Add-ons → Add-on Store → ⋮ → Repositories**.
2. Add `https://github.com/hlchanad/ha-tokyo-gas`.
3. Install **Tokyo Gas Scraper** from the store and configure it under
   **Configuration**.

#### Option B: Local Add-on Folder

1. Copy `addon/` to `/addons/local/tokyo-gas-scraper`.
2. In **Settings → Add-ons → Add-on Store**, click **⋮ → Check for updates** (or
   restart Home Assistant), then install **Tokyo Gas Scraper**.

The scraper hostname depends on how you installed it (port defaults to `8000`
and can be changed in the add-on Configuration tab, `1001–65535`):

- **Custom Add-on Repository (Option A):** Supervisor assigns
  `<repo-hash>-tokyo-gas-scraper`. Copy the exact **Hostname** shown on the
  add-on **Info** page and replace the integration's prefilled default URL
  with `http://<hostname>:8000` during setup.
- **Local Add-on Folder (Option B):** Supervisor assigns
  `local-tokyo-gas-scraper`, so the internal URL is
  `http://local-tokyo-gas-scraper:8000` (matches the integration's prefilled
  default).

### Custom Integration

#### Option A: HACS (recommended)

1. Open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/hlchanad/ha-tokyo-gas` with category **Integration**.
3. Install **Tokyo Gas** and restart Home Assistant.
4. Go to **Settings → Devices & services → Add Integration**, search for
   **Tokyo Gas Integration**, and enter the scraper address and optional API
   token.

#### Option B: Manual Copy

1. Copy `custom_components/tokyo_gas/` to
   `/config/custom_components/tokyo_gas` in your Home Assistant instance.
2. Restart Home Assistant.
3. Navigate to **Settings → Devices & services → Add Integration**.

   ![add-integration](assets/add-integration.png)
4. Search for **Tokyo Gas Integration** and enter the scraper address and
   optional API token.

## Configuration

### HAOS Add-on

Set the Tokyo Gas username and password, and optional API token, under
**Settings → Add-ons → Tokyo Gas Scraper → Configuration**. The add-on reads
these values from its Supervisor-managed `/data/options.json`.

- `api_token` (optional): if set, enter the matching value in the Home
  Assistant integration.
- `port` (default `8000`): allowed range `1001–65535`.
- `log_level` (default `info`): `trace`, `debug`, `info`, `warn`, `error`, or
  `fatal`.

### Docker Compose

Set `TOKYO_GAS_USERNAME` and `TOKYO_GAS_PASSWORD` in the environment when
starting Compose. `TOKYO_GAS_API_TOKEN` is optional. `PORT`, `LOG_LEVEL`, and
`TZ` default to `8000`, `info`, and `Asia/Tokyo`. `docker-compose.yml` defaults
`BUILD_FROM` to `amd64-base:latest`; switch it to `aarch64-base:latest` for
ARM64/Raspberry Pi hosts.

The scraper is available to Home Assistant at
`http://local-tokyo-gas-scraper:8000` on the internal Compose network; port
8000 is not published on the host. If Home Assistant runs in a separate Compose
stack, attach it to this same Docker network so the alias resolves, and update
the integration URL if you change `PORT`.

### Upgrading from Legacy Entries (v1 → v2)

Existing `v1` config entries migrate automatically to `v2`, removing retired
`username`, `password`, and `customer_number` fields from Home Assistant
storage. Configure your Tokyo Gas credentials in the add-on or Docker
environment instead. To change the scraper URL, optional API token, schedule
time, or usage label later without losing Energy Dashboard history, use
**⋮ → Reconfigure** on the integration entry.

## Usage

After installing the add-on and custom integration as mentioned above, data is
scraped automatically each day at `14:00:00` in Home Assistant's configured
timezone (configurable during setup or via **Reconfigure**). Duplicate entries
for the same normalized scraper URL are blocked automatically.

If you have multiple entries, the target statistic ID is shown in the
integration's `Electricity Usage Statistic ID` sensor:

![tokyo-gas-service](assets/tokyo-gas-service.png)
![statistic-id](assets/statistic-id.png)

### Custom Service

Use `tokyo_gas.fetch_electricity_usage` to fetch and insert historical
statistics manually (for example, after a temporary outage). Later cumulative
sums are recalculated automatically. Pass `end_delta_days` to backfill a
contiguous inclusive range (up to 90 days) in a single Tokyo Gas login session.

Note that `statistic` expects the **entity ID** of the sensor created by this
integration (not the raw statistic ID string).

```yaml
action: tokyo_gas.fetch_electricity_usage
data:
  # number of days in the past (oldest day, 1–90)
  delta_days: 7
  # optional ending offset (inclusive, 1–90, <= delta_days) to reuse one login
  end_delta_days: 1
  # the entity ID of the Electricity Usage Statistic ID sensor
  statistic: sensor.foobar_electricity_usage_stat_id
```

![service.png](assets/service.png)

## Known Issues

The scraper occasionally times out in Playwright on the Tokyo Gas website. If
a scheduled import fails (HTTP error, empty/all-null usage, or statistics
insertion error), Home Assistant raises a persistent Repair issue. It clears
automatically after the next successful scheduled or manual import. Use
`tokyo_gas.fetch_electricity_usage` with a date range (up to 90 days inclusive)
to backfill missing days in a single login session.

## License

[ISC](LICENSE)
