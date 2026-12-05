"""Tests for the setup screens."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.nofrills_api_wrapper.const import DOMAIN

USER_INPUT = {
    "name": "Encoder 3 - Set channel",
    "host": "10.0.13.213",
    "path": "/setpro.cgi?playindex=1",
    "auth": "basic",
    "username": "admin",
    "password": "pw",
    "method": "GET",
    "timeout": 10,
    "verify_ssl": True,
}


async def _start(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result


async def test_dropdown_flow(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["step_id"] == "variable_type"
    assert result["description_placeholders"]["name"] == "playindex"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"type": "dropdown"})
    assert result["step_id"] == "variable_dropdown"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"options": "Studio A=1\nLobby=3", "default": "Studio B"}
    )
    assert result["errors"] == {"default": "default_not_accepted"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"options": "Studio A=1\nLobby=3", "default": "Lobby"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Encoder 3 - Set channel"
    data = result["data"]
    assert data["host"] == "http://10.0.13.213"
    assert data["variables"] == [
        {
            "name": "playindex",
            "type": "dropdown",
            "options": [{"label": "Studio A", "value": "1"}, {"label": "Lobby", "value": "3"}],
            "default": "3",
        }
    ]


async def test_number_flow_and_errors(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, "host": "ftp://x"}
    )
    assert result["errors"] == {"host": "invalid_host"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, "username": ""}
    )
    assert result["errors"] == {"username": "username_required"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"type": "number"})
    assert result["step_id"] == "variable_number"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"default": 1, "min": 5, "max": 2, "step": 1}
    )
    assert result["errors"] == {"max": "min_above_max"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"default": 1, "min": 1, "max": 16, "step": 1}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["variables"][0]["default"] == 1.0


async def test_no_variables_creates_entry_directly(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, "path": "/reboot.cgi", "auth": "none", "username": ""}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["variables"] == []
