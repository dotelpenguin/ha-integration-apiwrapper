"""No frills API Wrapper: send simple configured HTTP requests from Home Assistant."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import ATTR_CONFIG_ENTRY_ID, ATTR_VARIABLES, DOMAIN, SERVICE_SEND
from .endpoint import ApiWrapperConfigEntry, Endpoint

PLATFORMS = [
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SEND_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_VARIABLES, default={}): vol.Schema(
            {cv.string: vol.Any(str, int, float, bool)}
        ),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the send action."""

    async def _send(call: ServiceCall) -> ServiceResponse:
        entry_id = call.data[ATTR_CONFIG_ENTRY_ID]
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(f"No No frills API Wrapper entry with id {entry_id}")
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(f"{entry.title} is not loaded")
        endpoint: Endpoint = entry.runtime_data
        try:
            result = await endpoint.async_send(call.data[ATTR_VARIABLES])
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        if result.error:
            raise HomeAssistantError(f"{entry.title}: {result.error}")
        response: dict[str, Any] = {
            "url": result.url,
            "status_code": result.status_code,
            "ok": result.ok,
            "body": result.body,
        }
        return response

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND,
        _send,
        schema=SEND_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ApiWrapperConfigEntry) -> bool:
    """Set up one endpoint."""
    entry.runtime_data = Endpoint(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ApiWrapperConfigEntry) -> bool:
    """Unload an endpoint."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
