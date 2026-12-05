"""The Send button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .endpoint import ApiWrapperConfigEntry
from .entity import ApiWrapperEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the Send button."""
    async_add_entities([SendButton(entry)])


class SendButton(ApiWrapperEntity, ButtonEntity):
    """Sends the request with the current values."""

    _attr_translation_key = "send"

    def __init__(self, entry: ApiWrapperConfigEntry) -> None:
        """Set up the button."""
        super().__init__(entry, "send")

    async def async_press(self) -> None:
        """Send the request. The result sensor records what happened."""
        result = await self.endpoint.async_send()
        if result.error:
            raise HomeAssistantError(result.error)
        if not result.ok:
            raise HomeAssistantError(f"The device returned HTTP {result.status_code}")
