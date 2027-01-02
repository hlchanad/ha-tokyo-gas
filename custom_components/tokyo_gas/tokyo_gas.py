"""Wrap API calls to the custom addon, which scrapes data from TokyoGas"""

import logging
from datetime import datetime
from typing import TypedDict, List

import aiohttp

_LOGGER = logging.getLogger(__name__)


class ScraperError(Exception):
    """Raised when the scraper returns an unexpected upstream error."""


class Usage(TypedDict):
    """TypedDict for the daily usage"""
    date: datetime
    usage: float


class TokyoGas:
    """Wrapper for API calls to the custom addon"""

    def __init__(self, domain: str, api_token: str | None = None):
        self._domain = domain.rstrip("/")
        self._api_token = api_token.strip() if api_token else None
        self.last_error: str | None = None

    def _headers(self) -> dict[str, str]:
        if self._api_token:
            return {"Authorization": f"Bearer {self._api_token}"}
        return {}

    async def verify_credentials(
            self,
            session: aiohttp.ClientSession,
    ) -> bool:
        """Call the POST /login API to see if the credentials are good"""

        async with session.post(
                url=f"{self._domain}/login",
                headers=self._headers(),
                json={},
                timeout=aiohttp.ClientTimeout(total=60),
        ) as response:
            _LOGGER.info("Login result, status: %s", response.status)
            if 200 <= response.status < 300:
                return True
            if response.status == 401:
                return False
            _LOGGER.error("Scraper returned status %s", response.status)
            raise ScraperError(f"Scraper returned status {response.status}")


    async def _request_electricity_usage(
            self,
            session: aiohttp.ClientSession,
            params: dict[str, str],
            timeout_seconds: int,
    ) -> List[Usage] | None:
        """Call GET /electricity-usages with the given query parameters."""
        self.last_error = None
        try:
            async with session.get(
                    url=f"{self._domain}/electricity-usages",
                    params=params,
                    headers=self._headers(),
                    timeout=aiohttp.ClientTimeout(total=timeout_seconds),
            ) as response:
                if not 200 <= response.status < 300:
                    self.last_error = f"Scraper returned HTTP {response.status}"
                    _LOGGER.error("Scraper returned status %s", response.status)
                    return None
                data = await response.json()

                return [Usage(
                    date=datetime.fromisoformat(record["date"]),
                    usage=record["usage"],
                ) for record in data]
        except TimeoutError:
            self.last_error = "Request timed out"
            _LOGGER.error("Failed to fetch usage from scraper (TimeoutError)")
            return None
        except Exception as error:
            self.last_error = type(error).__name__
            _LOGGER.error("Failed to fetch usage from scraper (%s)", type(error).__name__)
            return None

    async def fetch_electricity_usage(
            self,
            session: aiohttp.ClientSession,
            date: datetime,
    ) -> List[Usage] | None:
        """Call the GET /electricity-usages API to fetch daily electricity usage"""
        return await self._request_electricity_usage(
            session=session,
            params={"date": date.strftime("%Y-%m-%d")},
            timeout_seconds=60,
        )

    async def fetch_electricity_usage_range(
            self,
            session: aiohttp.ClientSession,
            start_date: datetime,
            end_date: datetime,
    ) -> List[Usage] | None:
        """Call GET /electricity-usages for an inclusive date range in one login."""
        days = (end_date.date() - start_date.date()).days + 1
        return await self._request_electricity_usage(
            session=session,
            params={
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
            },
            timeout_seconds=max(60, 20 * days),
        )
