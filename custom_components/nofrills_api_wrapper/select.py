"""Dropdown variables."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import TYPE_DROPDOWN, VAR_OPTIONS
from .endpoint import ApiWrapperConfigEntry
from .entity import VariableEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a select entity for each dropdown variable."""
    async_add_entities(
        VariableSelect(entry, var)
        for var in entry.runtime_data.variables.values()
        if var["type"] == TYPE_DROPDOWN
    )


class VariableSelect(VariableEntity, SelectEntity, RestoreEntity):
    """A dropdown variable. Shows labels, sends values."""

    def __init__(self, entry: ApiWrapperConfigEntry, variable: dict) -> None:
        """Set the options."""
        super().__init__(entry, variable)
        self._label_to_value = {o["label"]: o["value"] for o in variable[VAR_OPTIONS]}
        self._attr_options = list(self._label_to_value)

    async def async_added_to_hass(self) -> None:
        """Restore the last choice."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self._restore(state, state.state)

    @property
    def current_option(self) -> str | None:
        """The label of the current value."""
        for label, value in self._label_to_value.items():
            if value == self.current:
                return label
        return None

    async def async_select_option(self, option: str) -> None:
        """Choose an option by label."""
        self.endpoint.set_value(self.var_name, self._label_to_value[option])
        self.async_write_ha_state()
