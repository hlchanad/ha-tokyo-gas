"""Constants file"""

from homeassistant.const import Platform

DOMAIN = "tokyo_gas"

PLATFORMS = [Platform.SENSOR]

CONF_API_TOKEN = "api_token"
CONF_STAT_LABEL_ELECTRICITY_USAGE = "electricity_usage_label"

STAT_ELECTRICITY_USAGE = "electricity_usage"
