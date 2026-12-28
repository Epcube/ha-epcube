"""Button platform for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity

from .control import build_control_payload
from .entity import EpCubeEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EpCubeDataUpdateCoordinator
    from .data import EpCubeConfigEntry


async def async_apply_pending(
    coordinator: EpCubeDataUpdateCoordinator,
) -> None:
    """Send the staged control values to the device."""
    data = coordinator.config_entry.runtime_data
    if not data.pending:
        return
    telemetry = coordinator.data
    values = telemetry.values if telemetry is not None else {}
    payload = build_control_payload(data.pending, values)
    if data.modbus is not None:
        await data.modbus.async_write_fields(data.modbus_fields, payload)
    else:
        await data.client.async_set_control(payload)
    data.pending.clear()
    # Control succeeded: force one telemetry refresh instead of a debounced
    # request so the new state is fetched immediately.
    await coordinator.async_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the apply button."""
    async_add_entities([EpCubeApplyButton(entry.runtime_data.coordinator)])


class EpCubeApplyButton(EpCubeEntity, ButtonEntity):
    """Button that applies staged control values to the device."""

    _attr_translation_key = "switch_mode"

    def __init__(self, coordinator: EpCubeDataUpdateCoordinator) -> None:
        """Initialize the apply button."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_apply_controls"

    async def async_press(self) -> None:
        """Send the staged control values to the device."""
        await async_apply_pending(self.coordinator)
