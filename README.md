# TokyoGas Scraper for Home Assistant

Scrape electricity usage data from TokyoGas at 14:00 every day. It integrates 
into Home Assistant by addon and custom component. You may add the scraped 
statistics to the Energy dashboard.

![energy-dashboard](assets/energy-dashboard.png)
![tokyo-gas-dashboard](assets/tokyo-gas-dashboard.png)

> [!WARNING]
> This is still **under construction**. It might be unstable and use it on your
> own risk.

> [!WARNING]
> This is the first time I write Python and extend Home Assistant. The code might
> not be ideal.

## Installation

### Addon

1. Copy the whole `/addon` folder to `/addons/local/tokyo-gas-scraper` in your Home Assistant 
   instance
2. Restart the Home Assistant instance
3. Navigate to `Settings` > `Add-ons` > `Add-on Store` 

   ![addon-store](assets/addon-store.png)
4. Install the addon
5. The scraper is available to Home Assistant at
   `http://local-tokyo-gas-scraper:8000` on the internal add-on network. The
   listening port can be changed in the add-on Configuration tab.

### Custom Component

1. Copy the whole `/custom_component` folder to 
   `/config/custom_components/tokyo_gas` in your Home Assistant instance
2. Restart the Home Assistant instance
3. Navigate to `Settings` > `Devices & services` > `Add Integration`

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

The scraper occasionally fails to scrape because of timeout in playwright. 
There might be some funny handling in the TokyoGas website that I am not 
aware of. If the CPU/ memory of the addon goes high, restart it and run the 
custom service to fill the gaps.

## Up-coming plans

- Support options modification for custom component after initialization
- Write test cases for all files
- Support multiple customer number in one account
