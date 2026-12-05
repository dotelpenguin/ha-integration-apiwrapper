"""Base entity for No frills API Wrapper."""

from __future__ import annotations

import contextlib
import hashlib
import json
from typing import Any

from homeassistant.core import State
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_HOST, DOMAIN
from .endpoint import ApiWrapperConfigEntry, Endpoint
from .parser import normalize_host


class ApiWrapperEntity(Entity):
    """One entity belonging to an endpoint's device."""

    _attr_has_entity_name = True

    def __init__(self, entry: ApiWrapperConfigEntry, key: str) -> None:
        """Set up ids and device info."""
        self.endpoint: Endpoint = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="No frills API Wrapper",
            model=self.endpoint.config[CONF_HOST],
            configuration_url=normalize_host(self.endpoint.config[CONF_HOST]),
        )


class VariableEntity(ApiWrapperEntity):
    """An entity that edits one variable's current value."""

    def __init__(self, entry: ApiWrapperConfigEntry, variable: dict[str, Any]) -> None:
        """Set up for one variable."""
        super().__init__(entry, f"var_{variable['name']}")
        self.variable = variable
        self.var_name: str = variable["name"]
        self._attr_name = self.var_name
        # Changes whenever the variable's settings change in Reconfigure, so a
        # value saved under old settings is not restored over a new default.
        self._settings_id = hashlib.sha1(
            json.dumps(variable, sort_keys=True, default=str).encode()
        ).hexdigest()[:12]
        self._attr_extra_state_attributes = {"settings_id": self._settings_id}

    @property
    def current(self) -> Any:
        """The variable's current value."""
        return self.endpoint.values[self.var_name]

    def _restore(self, state: State, raw: Any) -> None:
        """Restore a saved value if the settings are unchanged and it is still accepted."""
        if state.attributes.get("settings_id") != self._settings_id:
            return
        with contextlib.suppress(ValueError, KeyError):
            self.endpoint.set_value(self.var_name, raw)
