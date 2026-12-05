"""Text variables."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import TYPE_TEXT, VAR_MAX_LENGTH, VAR_PATTERN
from .endpoint import ApiWrapperConfigEntry
from .entity import VariableEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a text entity for each text variable."""
    async_add_entities(
        VariableText(entry, var)
        for var in entry.runtime_data.variables.values()
        if var["type"] == TYPE_TEXT
    )


class VariableText(VariableEntity, TextEntity, RestoreEntity):
    """A text variable."""

    def __init__(self, entry: ApiWrapperConfigEntry, variable: dict) -> None:
        """Set length and pattern limits."""
        super().__init__(entry, variable)
        self._attr_native_min = 0
        self._attr_native_max = min(variable.get(VAR_MAX_LENGTH) or 255, 255)
        if variable.get(VAR_PATTERN):
            self._attr_pattern = variable[VAR_PATTERN]

    async def async_added_to_hass(self) -> None:
        """Restore the last value."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self._restore(state, state.state)

    @property
    def native_value(self) -> str:
        """Current value."""
        return self.current

    async def async_set_value(self, value: str) -> None:
        """Set a new value."""
        self.endpoint.set_value(self.var_name, value)
        self.async_write_ha_state()
