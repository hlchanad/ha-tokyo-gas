"""Tests for the Tokyo Gas scraper client."""

# pylint: disable=too-few-public-methods

from datetime import datetime
from unittest.mock import Mock

import pytest

from custom_component.tokyo_gas import ScraperError, TokyoGas


class Response:
    """Async response context manager for scraper requests."""

    def __init__(self, status, payload=None):
        """Store the status and response payload."""
        self.status = status
        self.payload = payload or []

    async def __aenter__(self):
        """Enter the fake response context."""
        return self

    async def __aexit__(self, *_args):
        """Exit the fake response context."""
        return None

    async def json(self):
        """Return the configured JSON payload."""
        return self.payload


class Session:
    """Session fake recording request arguments."""

    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.post = Mock(side_effect=self.request)
        self.get = Mock(side_effect=self.request)

    def request(self, **_kwargs):
        """Return a response context or raise the configured error."""
        if self.error:
            raise self.error
        return self.response


@pytest.mark.parametrize(
    ("token", "expected"),
    [("  secret-token  ", {"Authorization": "Bearer secret-token"}), ("  ", {})],
)
def test_headers_trim_token_and_omit_blank(token, expected):
    """Authorization is trimmed and omitted for a blank token."""
    headers = getattr(TokyoGas("http://localhost/", token), "_headers")()
    assert headers == expected


@pytest.mark.parametrize(("status", "result"), [(204, True), (401, False)])
async def test_verify_credentials_posts_empty_json_and_bearer(status, result):
    """Credential checks send an empty JSON body and return status result."""
    session = Session(Response(status))
    client = TokyoGas("http://localhost/", " token ")
    assert await client.verify_credentials(session) is result
    session.post.assert_called_once()
    kwargs = session.post.call_args.kwargs
    assert kwargs["json"] == {}
    assert kwargs["headers"] == {"Authorization": "Bearer token"}


@pytest.mark.parametrize("status", [415, 502])
async def test_verify_credentials_raises_for_unexpected_status(status):
    """Unexpected login statuses raise a scraper error."""
    with pytest.raises(ScraperError):
        await TokyoGas("http://localhost").verify_credentials(Session(Response(status)))


async def test_fetch_usage_parses_date_and_usage():
    """Successful usage responses are parsed into date and usage records."""
    session = Session(Response(200, [{"date": "2026-12-01", "usage": 12.5}]))
    result = await TokyoGas("http://localhost").fetch_electricity_usage(
        session, datetime(2026, 12, 1)
    )
    assert result == [{"date": datetime(2026, 12, 1), "usage": 12.5}]
    session.get.assert_called_once()
    assert session.get.call_args.kwargs["params"] == {"date": "2026-12-01"}


@pytest.mark.parametrize("status", [401, 502])
async def test_fetch_usage_returns_none_for_non_success_status(status):
    """Non-success responses return no usage records."""
    result = await TokyoGas("http://localhost").fetch_electricity_usage(
        Session(Response(status)), datetime(2026, 12, 1)
    )
    assert result is None


async def test_fetch_usage_returns_none_for_client_exception():
    """Client exceptions are converted to a missing-usage result."""
    result = await TokyoGas("http://localhost").fetch_electricity_usage(
        Session(error=RuntimeError("offline")), datetime(2026, 12, 1)
    )
    assert result is None
