"""Runtime state for one configured endpoint (one config entry)."""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.httpx_client import get_async_client
from homeassistant.util.ssl import get_default_context, get_default_no_verify_context

from .client import SendResult, send_request
from .const import (
    CONF_AUTH,
    CONF_HOST,
    CONF_METHOD,
    CONF_PASSWORD,
    CONF_PATH,
    CONF_RESPONSE_PATTERN,
    CONF_TIMEOUT,
    CONF_USERNAME,
    CONF_VARIABLES,
    CONF_VERIFY_SSL,
    DEFAULT_TIMEOUT,
    VAR_NAME,
)
from .parser import build_url, coerce_value, default_value, extract_response, to_wire

_LOGGER = logging.getLogger(__name__)

type ApiWrapperConfigEntry = ConfigEntry[Endpoint]


class Endpoint:
    """Holds current variable values and sends the request."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Set up from the config entry."""
        self.hass = hass
        self.entry = entry
        self.config: dict[str, Any] = {**entry.data, **entry.options}
        self.variables: dict[str, dict[str, Any]] = {
            var[VAR_NAME]: var for var in self.config.get(CONF_VARIABLES, [])
        }
        self.values: dict[str, Any] = {
            name: default_value(var) for name, var in self.variables.items()
        }
        self.last_result: SendResult | None = None
        self.last_response: str | None = None
        self._lenient = False
        self._listeners: list[Callable[[], None]] = []

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register a callback run after each send. Returns a remover."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def set_value(self, name: str, value: Any) -> None:
        """Set a variable's current value after checking it."""
        self.values[name] = coerce_value(self.variables[name], value)

    def preview_url(self, overrides: dict[str, Any] | None = None) -> str:
        """Return the URL that would be sent. Raises ValueError on bad overrides."""
        values = dict(self.values)
        for name, value in (overrides or {}).items():
            if name not in self.variables:
                raise ValueError(f"Unknown variable: {name}")
            values[name] = coerce_value(self.variables[name], value)
        wire = {name: to_wire(self.variables[name], v) for name, v in values.items()}
        return build_url(self.config[CONF_HOST], self.config[CONF_PATH], wire)

    async def async_send(self, overrides: dict[str, Any] | None = None) -> SendResult:
        """Send the request with current values plus any one-off overrides."""
        url = self.preview_url(overrides)
        verify_ssl = self.config.get(CONF_VERIFY_SSL, True)
        client = get_async_client(self.hass, verify_ssl=verify_ssl)
        method = self.config.get(CONF_METHOD, "GET")
        result = await send_request(
            client,
            url,
            method,
            self.config.get(CONF_AUTH, "none"),
            self.config.get(CONF_USERNAME),
            self.config.get(CONF_PASSWORD),
            float(self.config.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)),
            ssl_context=get_default_context() if verify_ssl else get_default_no_verify_context(),
            lenient=self._lenient,
        )
        if result.used_lenient and not self._lenient:
            _LOGGER.info(
                "%s sent a reply that breaks HTTP rules; using the forgiving client from now on",
                self.config[CONF_HOST],
            )
            self._lenient = True
        if result.error:
            _LOGGER.warning("%s %s failed: %s", method, url, result.error)
        elif not result.ok:
            _LOGGER.warning("%s %s returned HTTP %s", method, url, result.status_code)
        else:
            _LOGGER.debug("%s %s returned HTTP %s", method, url, result.status_code)
        self.last_result = result
        if result.status_code is not None:
            self.last_response = extract_response(
                result.body, self.config.get(CONF_RESPONSE_PATTERN)
            )
        for listener in list(self._listeners):
            listener()
        return result
