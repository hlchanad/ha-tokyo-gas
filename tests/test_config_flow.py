"""Tests for the Tokyo Gas config flow."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.tokyo_gas import config_flow as flow_mod
from custom_components.tokyo_gas.const import CONF_API_TOKEN, CONF_STAT_LABEL_ELECTRICITY_USAGE


def make_flow():
    """Create a config flow bound to a minimal hass object."""
    flow = flow_mod.TokyoGasConfigFlow()
    flow.hass = SimpleNamespace()
    return flow


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [(True, None), (False, "invalid_credentials")],
)
async def test_user_step_handles_form_success_and_invalid(outcome, expected):
    """User step renders the form, creates entries on success, or flags errors."""
    flow = make_flow()
    with patch.object(flow_mod, "async_get_clientsession", return_value=None):
        initial = await flow.async_step_user(None)
    assert initial["type"] == "form"

    user_input = {
        "domain": "http://localhost:8000",
        CONF_API_TOKEN: "tok",
        "trigger_time": "14:00:00",
        CONF_STAT_LABEL_ELECTRICITY_USAGE: "Home",
    }
    client = SimpleNamespace(verify_credentials=AsyncMock(return_value=outcome))
    with (
        patch.object(flow_mod, "TokyoGas", return_value=client),
        patch.object(flow_mod, "async_get_clientsession", return_value=None),
    ):
        result = await flow.async_step_user(user_input)
    if expected is None:
        assert result["type"] == "create_entry"
        assert result["title"] == "Home"
    else:
        assert result["type"] == "form"
        assert result["errors"] == {"base": expected}


async def test_user_step_maps_exception_to_network_error():
    """Unexpected client exceptions surface as network_error."""
    flow = make_flow()
    client = SimpleNamespace(verify_credentials=AsyncMock(side_effect=RuntimeError("down")))
    with (
        patch.object(flow_mod, "TokyoGas", return_value=client),
        patch.object(flow_mod, "async_get_clientsession", return_value=None),
    ):
        result = await flow.async_step_user({
            "domain": "http://localhost:8000",
            "trigger_time": "14:00:00",
        })
    assert result["errors"] == {"base": "network_error"}


async def test_reconfigure_updates_or_reports_error():
    """Reconfigure keeps entry data shape, handles errors, and supports defaults."""
    flow = make_flow()
    entry = SimpleNamespace(data={
        "domain": "http://localhost:8000",
        CONF_API_TOKEN: "old",
        "trigger_time": "14:00:00",
        CONF_STAT_LABEL_ELECTRICITY_USAGE: "Old",
    })
    setattr(flow, "_get_reconfigure_entry", Mock(return_value=entry))

    form = await flow.async_step_reconfigure(None)
    assert form["type"] == "form"

    bad_client = SimpleNamespace(verify_credentials=AsyncMock(return_value=False))
    with (
        patch.object(flow_mod, "TokyoGas", return_value=bad_client),
        patch.object(flow_mod, "async_get_clientsession", return_value=None),
    ):
        err_result = await flow.async_step_reconfigure({
            "domain": "http://localhost:8000",
            "trigger_time": "14:00:00",
        })
    assert err_result["errors"] == {"base": "invalid_credentials"}

    ok_client = SimpleNamespace(verify_credentials=AsyncMock(return_value=True))
    with (
        patch.object(flow_mod, "TokyoGas", return_value=ok_client),
        patch.object(flow_mod, "async_get_clientsession", return_value=None),
        patch.object(
            flow,
            "async_update_reload_and_abort",
            return_value={"type": "abort"},
        ) as update_abort,
    ):
        ok_result = await flow.async_step_reconfigure({
            "domain": "http://localhost:8000",
            "trigger_time": "15:00:00",
            CONF_STAT_LABEL_ELECTRICITY_USAGE: "New",
        })
    assert ok_result["type"] == "abort"
    update_abort.assert_called_once()
    kwargs = update_abort.call_args.kwargs
    assert kwargs["title"] == "New"
    assert kwargs["data"][CONF_API_TOKEN] == ""
    assert flow.is_matching(make_flow()) is False
