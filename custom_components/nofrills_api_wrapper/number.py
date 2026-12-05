"""Number variables."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import TYPE_NUMBER, VAR_MAX, VAR_MIN, VAR_STEP
from .endpoint import ApiWrapperConfigEntry
from .entity import VariableEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a number entity for each number variable."""
    async_add_entities(
        VariableNumber(entry, var)
        for var in entry.runtime_data.variables.values()
        if var["type"] == TYPE_NUMBER
    )


class VariableNumber(VariableEntity, NumberEntity, RestoreEntity):
    """A number variable."""

    _attr_mode = NumberMode.BOX

    def __init__(self, entry: ApiWrapperConfigEntry, variable: dict) -> None:
        """Set limits from the variable's accepted values."""
        super().__init__(entry, variable)
        self._attr_native_min_value = (
            variable.get(VAR_MIN) if variable.get(VAR_MIN) is not None else -1e9
        )
        self._attr_native_max_value = (
            variable.get(VAR_MAX) if variable.get(VAR_MAX) is not None else 1e9
        )
        self._attr_native_step = variable.get(VAR_STEP) or 1

    async def async_added_to_hass(self) -> None:
        """Restore the last value."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self._restore(state, state.state)

    @property
    def native_value(self) -> float:
        """Current value."""
        return self.current

    async def async_set_native_value(self, value: float) -> None:
        """Set a new value."""
        self.endpoint.set_value(self.var_name, value)
        self.async_write_ha_state()
