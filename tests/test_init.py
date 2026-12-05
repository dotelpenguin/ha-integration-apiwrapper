"""Tests for entities, the Send button and the send action."""

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import httpx
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import respx

from custom_components.nofrills_api_wrapper.const import DOMAIN

DATA = {
    "name": "Encoder 3",
    "host": "http://10.0.13.213",
    "path": "/setpro.cgi?playindex=1&mute=0",
    "auth": "basic",
    "username": "admin",
    "password": "pw",
    "method": "GET",
    "timeout": 5,
    "verify_ssl": True,
    "variables": [
        {
            "name": "playindex",
            "type": "dropdown",
            "options": [{"label": "Studio A", "value": "1"}, {"label": "Lobby", "value": "3"}],
            "default": "1",
        },
        {"name": "mute", "type": "boolean", "on_value": "1", "off_value": "0", "default": False},
    ],
}


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Encoder 3", data=DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _eid(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")


@respx.mock
async def test_select_then_press_sends(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    route = respx.get("http://10.0.13.213/setpro.cgi?playindex=3&mute=1").mock(
        return_value=httpx.Response(200, text="OK")
    )
    select_id = _eid(hass, entry, "select", "var_playindex")
    switch_id = _eid(hass, entry, "switch", "var_mute")
    sensor_id = _eid(hass, entry, "sensor", "last_result")
    assert hass.states.get(select_id).state == "Studio A"
    assert hass.states.get(sensor_id).state == "never_sent"

    await hass.services.async_call(
        "select", "select_option", {"entity_id": select_id, "option": "Lobby"}, blocking=True
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch_id}, blocking=True)
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, entry, "button", "send")}, blocking=True
    )

    assert route.called
    request = route.calls.last.request
    assert request.headers["Authorization"].startswith("Basic ")
    state = hass.states.get(sensor_id)
    assert state.state == "ok"
    assert state.attributes["body"] == "OK"
    assert state.attributes["status_code"] == 200


@respx.mock
async def test_send_action_overrides_and_errors(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    respx.get("http://10.0.13.213/setpro.cgi?playindex=3&mute=0").mock(
        return_value=httpx.Response(200, text="done")
    )
    response = await hass.services.async_call(
        DOMAIN,
        "send",
        {"config_entry_id": entry.entry_id, "variables": {"playindex": "Lobby"}},
        blocking=True,
        return_response=True,
    )
    assert response["body"] == "done"
    # Overrides are one-off: the dropdown keeps its value.
    assert hass.states.get(_eid(hass, entry, "select", "var_playindex")).state == "Studio A"

    with pytest.raises(ServiceValidationError, match="one of"):
        await hass.services.async_call(
            DOMAIN,
            "send",
            {"config_entry_id": entry.entry_id, "variables": {"playindex": "9"}},
            blocking=True,
        )


@respx.mock
async def test_press_reports_http_error(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    respx.get(url__startswith="http://10.0.13.213/").mock(
        return_value=httpx.Response(500, text="nope")
    )
    with pytest.raises(HomeAssistantError, match="HTTP 500"):
        await hass.services.async_call(
            "button", "press", {"entity_id": _eid(hass, entry, "button", "send")}, blocking=True
        )
    assert hass.states.get(_eid(hass, entry, "sensor", "last_result")).state == "error"


@respx.mock
async def test_digest_auth(hass: HomeAssistant) -> None:
    challenge = 'Digest realm="enc", nonce="abc", qop="auth", algorithm=MD5'
    route = respx.get("http://10.0.13.213/reboot.cgi").mock(
        side_effect=[
            httpx.Response(401, headers={"WWW-Authenticate": challenge}),
            httpx.Response(200, text="rebooting"),
        ]
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Reboot",
        data={**DATA, "path": "/reboot.cgi", "auth": "digest", "variables": []},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, entry, "button", "send")}, blocking=True
    )
    assert route.call_count == 2
    assert route.calls.last.request.headers["Authorization"].startswith("Digest ")


@respx.mock
async def test_malformed_reply_switches_to_forgiving_client(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    from unittest.mock import AsyncMock, patch

    from custom_components.nofrills_api_wrapper.lenient import LenientResponse

    route = respx.get(url__startswith="http://10.0.13.213/").mock(
        side_effect=httpx.RemoteProtocolError("illegal header line")
    )
    fake = AsyncMock(return_value=LenientResponse(200, {"content-type": "text/xml"}, b"<ok/>"))
    button = _eid(hass, entry, "button", "send")
    with patch("custom_components.nofrills_api_wrapper.client.lenient_request", fake):
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    # httpx is tried once; after that the endpoint goes straight to the forgiving client.
    assert route.call_count == 1
    assert fake.call_count == 2
    state = hass.states.get(_eid(hass, entry, "sensor", "last_result"))
    assert state.state == "ok"
    assert state.attributes["body"] == "<ok/>"


async def test_value_restored_after_restart(hass: HomeAssistant) -> None:
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    from custom_components.nofrills_api_wrapper.entity import VariableEntity

    entry = MockConfigEntry(domain=DOMAIN, title="Encoder 3", data=DATA)
    entry.add_to_hass(hass)
    # Work out the settings_id the select will have, then seed the restore cache.
    from custom_components.nofrills_api_wrapper.endpoint import Endpoint

    entry.runtime_data = Endpoint(hass, entry)
    settings_id = VariableEntity(entry, DATA["variables"][0])._settings_id
    mock_restore_cache(
        hass,
        [
            State("select.encoder_3_playindex", "Lobby", {"settings_id": settings_id}),
            State("switch.encoder_3_mute", "on", {"settings_id": "stale"}),
        ],
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("select.encoder_3_playindex").state == "Lobby"
    # Saved under different settings: the default wins.
    assert hass.states.get("switch.encoder_3_mute").state == "off"


@respx.mock
async def test_response_sensor_shows_reply(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    respx.get(url__startswith="http://10.0.13.213/").mock(
        return_value=httpx.Response(200, text="  <ok>channel 1</ok>\n")
    )
    response_id = _eid(hass, entry, "sensor", "response")
    assert hass.states.get(response_id).state == "unknown"
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, entry, "button", "send")}, blocking=True
    )
    assert hass.states.get(response_id).state == "<ok>channel 1</ok>"


@respx.mock
async def test_response_pattern_extracts_value(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Get channel",
        data={**DATA, "path": "/getpro.cgi", "variables": [], "response_pattern": r"index=(\d+)"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    route = respx.get("http://10.0.13.213/getpro.cgi")
    route.mock(return_value=httpx.Response(200, text="name=enc3\nplayindex=4\n"))
    button = _eid(hass, entry, "button", "send")
    response_id = _eid(hass, entry, "sensor", "response")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert hass.states.get(response_id).state == "4"
    # No match: unknown, while the full reply stays on Last result.
    route.mock(return_value=httpx.Response(200, text="busy"))
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert hass.states.get(response_id).state == "unknown"
    last = hass.states.get(_eid(hass, entry, "sensor", "last_result"))
    assert last.attributes["body"] == "busy"


async def test_invalid_response_pattern_rejected(hass: HomeAssistant) -> None:
    from homeassistant import config_entries

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    data = {k: v for k, v in DATA.items() if k != "variables"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**data, "response_pattern": "(unclosed"}
    )
    assert result["errors"] == {"response_pattern": "invalid_pattern"}
