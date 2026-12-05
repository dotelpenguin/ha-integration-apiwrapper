"""The Last result sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MAX_BODY_ATTR
from .endpoint import ApiWrapperConfigEntry
from .entity import ApiWrapperEntity

RESULT_STATES = ["ok", "error", "never_sent"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the Last result sensor."""
    async_add_entities([LastResultSensor(entry)])


class LastResultSensor(ApiWrapperEntity, SensorEntity):
    """State is ok/error; the response body and details are attributes."""

    _attr_translation_key = "last_result"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = RESULT_STATES

    def __init__(self, entry: ApiWrapperConfigEntry) -> None:
        """Set up the sensor."""
        super().__init__(entry, "last_result")

    async def async_added_to_hass(self) -> None:
        """Update whenever a request is sent."""
        await super().async_added_to_hass()
        self.async_on_remove(self.endpoint.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> str:
        """ok, error, or never_sent."""
        result = self.endpoint.last_result
        if result is None:
            return "never_sent"
        return "ok" if result.ok else "error"

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Details of the last request."""
        result = self.endpoint.last_result
        if result is None:
            return None
        return {
            "url": result.url,
            "method": result.method,
            "status_code": result.status_code,
            "body": result.body[:MAX_BODY_ATTR],
            "body_truncated": len(result.body) > MAX_BODY_ATTR,
            "error": result.error,
            "elapsed_ms": result.elapsed_ms,
            "sent_at": result.sent_at.isoformat(),
        }
