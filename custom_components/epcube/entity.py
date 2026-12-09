"""Base entity for the EpCube Cloud integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTRIBUTION,
    CONF_DEVICE_SN,
    CONF_NAME,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from .coordinator import EpCubeDataUpdateCoordinator


class EpCubeEntity(CoordinatorEntity[EpCubeDataUpdateCoordinator]):
    """Base entity for EpCube Cloud."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True
    _attr_should_poll = False

    # Whether ``available`` should also require the device to report online.
    # The connectivity binary sensor sets this to False so it can show "off"
    # while the rest of the entities go unavailable.
    _attr_available_requires_online = True

    def __init__(self, coordinator: EpCubeDataUpdateCoordinator) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_sn = entry.data[CONF_DEVICE_SN]
        name = entry.data.get(CONF_NAME) or device_sn
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_sn)},
            name=name,
            manufacturer=MANUFACTURER,
            model=MODEL,
        )

    @property
    def available(self) -> bool:
        """Return True if the coordinator succeeded and the device is online."""
        if not self._attr_available_requires_online:
            return super().available
        telemetry = self.coordinator.data
        return super().available and (telemetry is None or telemetry.online)
