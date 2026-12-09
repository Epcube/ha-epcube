"""Sensor platform for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)

from .entity import EpCubeEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EpCubeDataUpdateCoordinator
    from .data import EpCubeConfigEntry


def _coerce_number(value: Any) -> float | None:
    """Coerce a telemetry value to a float suitable for a sensor."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dynamic sensors from the backend field metadata."""
    coordinator = entry.runtime_data.coordinator
    fields = await entry.runtime_data.client.async_get_fields()
    async_add_entities(
        EpCubeSensor(coordinator, field)
        for field in fields
        if field.get("entity") and field.get("kind") == "sensor"
    )


class EpCubeSensor(EpCubeEntity, SensorEntity):
    """EpCube Cloud dynamic sensor class."""

    def __init__(
        self,
        coordinator: EpCubeDataUpdateCoordinator,
        field: dict[str, Any],
    ) -> None:
        """Initialize the sensor from a field descriptor."""
        super().__init__(coordinator)
        self._field_key = str(field["key"])
        self._field_type = str(field.get("type") or "number")
        self._attr_name = field.get("name") or self._field_key
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{self._field_key}"
        )

        unit = field.get("unit")
        if unit:
            self._attr_native_unit_of_measurement = unit

        device_class = field.get("deviceClass")
        if device_class:
            try:
                self._attr_device_class = SensorDeviceClass(device_class)
            except ValueError:
                pass

        state_class = field.get("stateClass")
        if state_class:
            try:
                self._attr_state_class = SensorStateClass(state_class)
            except ValueError:
                pass

        precision = field.get("precision")
        if isinstance(precision, int):
            self._attr_suggested_display_precision = precision

    @property
    def native_value(self) -> float | str | None:
        """Return the value of this field from the latest telemetry."""
        telemetry = self.coordinator.data
        if telemetry is None:
            return None
        value = telemetry.values.get(self._field_key)
        if value is None:
            return None
        if self._field_type == "string":
            return str(value)
        return _coerce_number(value)
