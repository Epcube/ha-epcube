"""Binary sensor platform for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .entity import EpCubeEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EpCubeDataUpdateCoordinator
    from .data import EpCubeConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dynamic binary sensors from the backend field metadata."""
    coordinator = entry.runtime_data.coordinator
    fields = await entry.runtime_data.client.async_get_fields()
    async_add_entities(
        EpCubeBinarySensor(coordinator, field)
        for field in fields
        if field.get("entity") and field.get("kind") == "binary_sensor"
    )


class EpCubeBinarySensor(EpCubeEntity, BinarySensorEntity):
    """EpCube Cloud dynamic binary sensor class."""

    # Show "off" instead of "unavailable" when the device goes offline.
    _attr_available_requires_online = False

    def __init__(
        self,
        coordinator: EpCubeDataUpdateCoordinator,
        field: dict[str, Any],
    ) -> None:
        """Initialize the binary sensor from a field descriptor."""
        super().__init__(coordinator)
        self._field_key = str(field["key"])
        self._attr_name = field.get("name") or self._field_key
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{self._field_key}"
        )

        device_class = field.get("deviceClass")
        if device_class:
            try:
                self._attr_device_class = BinarySensorDeviceClass(device_class)
            except ValueError:
                pass

    @property
    def is_on(self) -> bool:
        """Return True when the field value is truthy."""
        telemetry = self.coordinator.data
        if telemetry is None:
            return False
        return bool(telemetry.values.get(self._field_key))
