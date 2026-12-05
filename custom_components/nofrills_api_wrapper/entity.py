"""Base entity for No frills API Wrapper."""

from __future__ import annotations

import contextlib
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_HOST, DOMAIN
from .endpoint import ApiWrapperConfigEntry, Endpoint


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
            configuration_url=self.endpoint.config[CONF_HOST],
        )


class VariableEntity(ApiWrapperEntity):
    """An entity that edits one variable's current value."""

    def __init__(self, entry: ApiWrapperConfigEntry, variable: dict[str, Any]) -> None:
        """Set up for one variable."""
        super().__init__(entry, f"var_{variable['name']}")
        self.variable = variable
        self.var_name: str = variable["name"]
        self._attr_name = self.var_name

    @property
    def current(self) -> Any:
        """The variable's current value."""
        return self.endpoint.values[self.var_name]

    def _restore(self, raw: Any) -> None:
        """Restore a saved value if it is still accepted."""
        with contextlib.suppress(ValueError, KeyError):
            self.endpoint.set_value(self.var_name, raw)
