"""The Last result sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_RESPONSE_PATTERN, MAX_BODY_ATTR, MAX_STATE_LENGTH
from .endpoint import ApiWrapperConfigEntry
from .entity import ApiWrapperEntity

RESULT_STATES = ["ok", "error", "never_sent"]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ApiWrapperConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the Last result and Response sensors."""
    async_add_entities([LastResultSensor(entry), ResponseSensor(entry)])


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


class ResponseSensor(ApiWrapperEntity, RestoreSensor):
    """State is what the device returned, or the value the response pattern picks out.

    Kept across restarts. Cut to 255 characters (the Home Assistant limit);
    the full reply is in the Last result sensor's body attribute.
    """

    _attr_translation_key = "response"

    def __init__(self, entry: ApiWrapperConfigEntry) -> None:
        """Set up the sensor."""
        super().__init__(entry, "response")
        self._value: str | None = None
        self._pattern = self.endpoint.config.get(CONF_RESPONSE_PATTERN) or None

    async def async_added_to_hass(self) -> None:
        """Restore the last reply and update whenever a request is sent."""
        await super().async_added_to_hass()
        if (data := await self.async_get_last_sensor_data()) is not None and (
            (last := await self.async_get_last_state()) is not None
            and last.attributes.get("pattern") == self._pattern
        ):
            self._value = data.native_value
        self.async_on_remove(self.endpoint.add_listener(self._handle_send))

    def _handle_send(self) -> None:
        result = self.endpoint.last_result
        if result is not None and result.status_code is not None:
            value = self.endpoint.last_response
            self._value = None if value is None else value[:MAX_STATE_LENGTH]
        self.async_write_ha_state()

    @property
    def native_value(self) -> str | None:
        """The reply, or the extracted value; unknown when the pattern did not match."""
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The pattern in use and whether the state was cut."""
        full = self.endpoint.last_response
        return {
            "pattern": self._pattern,
            "truncated": full is not None and len(full) > MAX_STATE_LENGTH,
        }
