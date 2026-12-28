"""Define the form when creating a new entry in Devices/ Services page"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any, Self

import voluptuous as vol
from homeassistant.config_entries import ConfigFlowResult, ConfigFlow
from homeassistant.const import CONF_DOMAIN, CONF_TRIGGER_TIME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorType,
    TextSelectorConfig,
    TimeSelector,
    TimeSelectorConfig,
)

from .const import DOMAIN, CONF_API_TOKEN, CONF_STAT_LABEL_ELECTRICITY_USAGE
from .tokyo_gas import TokyoGas

_LOGGER = logging.getLogger(__name__)


def normalize_domain(domain: str) -> str:
    """Normalize a scraper URL for duplicate-entry detection."""
    return domain.strip().rstrip("/").lower()


class TokyoGasConfigFlow(ConfigFlow, domain=DOMAIN):
    """Define the form when creating a new entry in Devices/ Services page"""

    VERSION = 2
    MINOR_VERSION = 1

    def _data_schema(self, defaults: Mapping[str, Any] | None = None) -> vol.Schema:
        values = defaults or {}
        token_key = (
            vol.Optional(CONF_API_TOKEN, default=values[CONF_API_TOKEN])
            if values.get(CONF_API_TOKEN)
            else vol.Optional(CONF_API_TOKEN)
        )
        label_key = (
            vol.Optional(
                CONF_STAT_LABEL_ELECTRICITY_USAGE,
                default=values[CONF_STAT_LABEL_ELECTRICITY_USAGE],
            )
            if values.get(CONF_STAT_LABEL_ELECTRICITY_USAGE) is not None
            else vol.Optional(CONF_STAT_LABEL_ELECTRICITY_USAGE)
        )
        schema = {
            vol.Required(
                CONF_DOMAIN,
                default=values.get(CONF_DOMAIN, "http://local-tokyo-gas-scraper:8000"),
            ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
            token_key: TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
            vol.Required(
                CONF_TRIGGER_TIME,
                default=values.get(CONF_TRIGGER_TIME, "14:00:00"),
            ): TimeSelector(TimeSelectorConfig()),
            label_key: str,
        }
        return vol.Schema(schema)

    async def _validate_connection(self, user_input: dict[str, Any]) -> str | None:
        tokyo_gas = TokyoGas(
            domain=user_input[CONF_DOMAIN],
            api_token=user_input.get(CONF_API_TOKEN),
        )
        try:
            if await tokyo_gas.verify_credentials(session=async_get_clientsession(self.hass)):
                return None
            return "invalid_credentials"
        except Exception as error:
            _LOGGER.error("Failed to make API request /login (%s)", type(error).__name__)
            return "network_error"

    def _has_matching_entry(
        self, domain: str, exclude_entry_id: str | None = None
    ) -> bool:
        """Return True if another entry already uses this normalized scraper URL."""
        for existing in self._async_current_entries():
            if exclude_entry_id is not None and existing.entry_id == exclude_entry_id:
                continue
            existing_domain = existing.data.get(CONF_DOMAIN)
            if isinstance(existing_domain, str) and normalize_domain(existing_domain) == domain:
                return True
            if existing.unique_id and normalize_domain(existing.unique_id) == domain:
                return True
        return False

    async def async_step_user(
            self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors = {}

        if user_input is not None:
            error = await self._validate_connection(user_input)
            if error:
                errors["base"] = error

            if not errors:
                domain = normalize_domain(user_input[CONF_DOMAIN])
                if self._has_matching_entry(domain):
                    return self.async_abort(reason="already_configured")
                await self.async_set_unique_id(domain)
                self._abort_if_unique_id_configured()
                data = dict(user_input)
                data[CONF_DOMAIN] = domain
                # Store the user input and create a config entry ONLY WHEN no errors
                return self.async_create_entry(
                    title=user_input.get(CONF_STAT_LABEL_ELECTRICITY_USAGE) or "Tokyo Gas",
                    data=data,  # Store the user input for future use
                )

        # Display the form
        return self.async_show_form(
            step_id="user",
            description_placeholders=None,
            data_schema=self._data_schema(),  # type: ignore[arg-type]
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure an existing config entry without changing its entry ID."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            error = await self._validate_connection(user_input)
            if error:
                errors["base"] = error
            else:
                domain = normalize_domain(user_input[CONF_DOMAIN])
                if self._has_matching_entry(domain, exclude_entry_id=entry.entry_id):
                    return self.async_abort(reason="already_configured")
                data = {
                    CONF_DOMAIN: domain,
                    CONF_API_TOKEN: user_input.get(CONF_API_TOKEN) or "",
                    CONF_TRIGGER_TIME: user_input[CONF_TRIGGER_TIME],
                }
                label = user_input.get(CONF_STAT_LABEL_ELECTRICITY_USAGE)
                if label:
                    data[CONF_STAT_LABEL_ELECTRICITY_USAGE] = label
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=domain,
                    title=label or "Tokyo Gas",
                    data=data,
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._data_schema(entry.data),  # type: ignore[arg-type]
            errors=errors,
        )

    def is_matching(self, other_flow: Self) -> bool:
        """Return True if other_flow matches this flow (not used for user flow)."""
        return False  # Always false since we rely on unique_id
