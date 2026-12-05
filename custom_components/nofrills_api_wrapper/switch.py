"""Boolean variables."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import TYPE_BOOLEAN
from .endpoint import ApiWrapperConfigEntry
from .entity import VariableEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a switch entity for each boolean variable."""
    async_add_entities(
        VariableSwitch(entry, var)
        for var in entry.runtime_data.variables.values()
        if var["type"] == TYPE_BOOLEAN
    )


class VariableSwitch(VariableEntity, SwitchEntity, RestoreEntity):
    """A boolean variable. Changing it does not send anything by itself."""

    async def async_added_to_hass(self) -> None:
        """Restore the last value."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self._restore(state, state.state == STATE_ON)

    @property
    def is_on(self) -> bool:
        """Current value."""
        return bool(self.current)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set to on."""
        self.endpoint.set_value(self.var_name, True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Set to off."""
        self.endpoint.set_value(self.var_name, False)
        self.async_write_ha_state()
