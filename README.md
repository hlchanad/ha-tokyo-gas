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

1. Copy `/addon` to `/addons/local/tokyo-gas-scraper`.
2. Restart Home Assistant, then install it from
   **Settings → Add-ons → Add-on Store**.

The scraper is available to Home Assistant at
`http://local-tokyo-gas-scraper:8000` on the internal add-on network. The
listening port can be changed in the add-on Configuration tab.

### Custom Integration

#### Option A: HACS (recommended)

1. Open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/hlchanad/ha-tokyo-gas` with category **Integration**.
3. Install **Tokyo Gas** and restart Home Assistant.
4. Go to **Settings → Devices & services → Add Integration**, search for
   **Tokyo Gas**, and enter the scraper address and optional API token.

#### Option B: Manual Copy

1. Copy `/custom_components/tokyo_gas` to
   `/config/custom_components/tokyo_gas` in your Home Assistant instance.
2. Restart Home Assistant.
3. Navigate to **Settings → Devices & services → Add Integration**.

   ![add-integration](assets/add-integration.png)
4. Enter the scraper address and optional API token.

## Configuration

### HAOS Add-on

Set the Tokyo Gas username and password, and optional API token, under
**Settings → Add-ons → Tokyo Gas Scraper → Configuration**. The add-on reads
these values from its Supervisor-managed `/data/options.json`.

### Docker Compose

Set `TOKYO_GAS_USERNAME` and `TOKYO_GAS_PASSWORD` in the environment when
starting Compose. `TOKYO_GAS_API_TOKEN` is optional. `PORT`, `LOG_LEVEL`, and
`TZ` default to `8000`, `info`, and `Asia/Tokyo`. The scraper is available to
Home Assistant at `http://local-tokyo-gas-scraper:8000` on the internal Compose
network; port 8000 is not published on the host. If Home Assistant runs in a
separate Compose stack, attach it to this same Docker network so the alias
resolves, and update the integration URL if you change `PORT`.

## Usage

After installing the addon and custom component as mentioned above, the data
will be scraped for you automatically at next 14:00 (by default). In case 
there are quite a few integrations, and it might be confusing which statistic
ID should be used, the targeted statistic ID could be viewed in the service.

![tokyo-gas-service](assets/tokyo-gas-service.png)
![statistic-id](assets/statistic-id.png)

### Custom Service

A custom service could be triggered to fetch and insert the statistics manually.
It would be useful when somehow the data could not be fetched. Later cumulative
sums are recalculated automatically. Pass `end_delta_days` to backfill a
contiguous range (up to 90 days) in a single Tokyo Gas login session.

```yaml
action: tokyo_gas.fetch_electricity_usage
data:
  # number of days in the past (oldest day)
  delta_days: 7
  # optional ending offset (inclusive, <= delta_days) to reuse one login
  end_delta_days: 1
  # the entity id of the sensor by this integration
  statistic: sensor.foobar_electricity_usage_stat_id
```

![service.png](assets/service.png)

## Known Issues

The scraper occasionally times out in Playwright on the Tokyo Gas website. If
a scheduled import fails, Home Assistant raises a persistent Repair issue and
you can run `tokyo_gas.fetch_electricity_usage` with a date range (up to 90
days) to backfill in a single login session.

## License

[ISC](LICENSE)
