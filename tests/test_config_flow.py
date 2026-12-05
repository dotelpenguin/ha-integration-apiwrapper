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


async def test_reconfigure_keeps_password_and_prefills(hass: HomeAssistant) -> None:
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Encoder 3",
        data={
            **USER_INPUT,
            "host": "http://10.0.13.213",
            "variables": [
                {
                    "name": "playindex",
                    "type": "dropdown",
                    "options": [
                        {"label": "Studio A", "value": "1"},
                        {"label": "2", "value": "2"},
                    ],
                    "default": "1",
                }
            ],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    old_select = registry.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_var_playindex")
    assert old_select

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    defaults = {str(k): k.default() for k in result["data_schema"].schema if callable(k.default)}
    assert defaults["name"] == "Encoder 3"
    assert "password" not in defaults

    # New path adds a variable; password left blank must be kept.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **USER_INPUT,
            "name": "Encoder 3 renamed",
            "username": "root",
            "password": "",
            "path": "/setpro.cgi?playindex=1&mute=0",
        },
    )
    assert result["step_id"] == "variable_type"
    type_default = next(iter(result["data_schema"].schema)).default()
    assert type_default == "dropdown"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"type": "dropdown"})
    suggested = {
        str(k): k.description["suggested_value"]
        for k in result["data_schema"].schema
        if k.description and "suggested_value" in k.description
    }
    assert suggested["options"] == "Studio A=1\n2"
    assert suggested["default"] == "Studio A"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"options": "Studio A=1\nLobby=3", "default": "Lobby"}
    )
    # mute: change to a number instead of the guessed on/off.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"type": "number"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"default": 0, "step": 1}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()

    assert entry.title == "Encoder 3 renamed"
    assert entry.data["username"] == "root"
    assert entry.data["password"] == "pw"
    assert [v["name"] for v in entry.data["variables"]] == ["playindex", "mute"]
    assert registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_var_mute")
    assert hass.states.get(old_select).state == "Lobby"


async def test_reconfigure_removes_entities_for_dropped_variables(hass: HomeAssistant) -> None:
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="E",
        data={
            **USER_INPUT,
            "variables": [
                {
                    "name": "playindex",
                    "type": "number",
                    "default": 1,
                    "min": None,
                    "max": None,
                    "step": 1,
                }
            ],
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    number_id = registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_var_playindex")
    assert number_id

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, "password": "", "path": "/reboot.cgi"}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert registry.async_get(number_id) is None
    assert registry.async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_send")
