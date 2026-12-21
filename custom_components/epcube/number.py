"""Number platform for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .button import async_apply_pending
from .control import as_int, current_mode, lookup, to_camel
from .entity import EpCubeEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EpCubeDataUpdateCoordinator
    from .data import EpCubeConfigEntry

# Which SoC limits apply to each operating mode (camelCase, as returned by the
# telemetry). Keys are normalised with ``to_camel`` so both ``charge_soc`` and
# ``chargeSoc`` field keys work.
_SOC_VISIBILITY: dict[str, set[str]] = {
    "selfConsumption": {"dischargeSoc"},
    "backup": {"chargeSoc"},
    "dynamicPrice": {"chargeSoc", "dischargeSoc"},
    "tou": set(),
}
_VISIBILITY_KEYS = {"chargeSoc", "dischargeSoc"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dynamic number entities from the backend field metadata."""
    coordinator = entry.runtime_data.coordinator
    fields = await entry.runtime_data.client.async_get_fields()
    async_add_entities(
        EpCubeNumber(coordinator, field)
        for field in fields
        if field.get("entity") and field.get("kind") == "number"
    )


class EpCubeNumber(EpCubeEntity, NumberEntity):
    """EpCube Cloud dynamic number class."""

    _attr_native_min_value = 5
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: EpCubeDataUpdateCoordinator,
        field: dict[str, Any],
    ) -> None:
        """Initialize the number from a field descriptor."""
        super().__init__(coordinator)
        self._field_key = str(field["key"])
        self._control_key = to_camel(self._field_key)
        self._attr_name = field.get("name") or self._field_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self._field_key}"
        unit = field.get("unit")
        if unit:
            self._attr_native_unit_of_measurement = unit
        self._attr_native_value = as_int(field.get("value"))

    async def async_added_to_hass(self) -> None:
        """Apply the initial visibility once the entity is registered."""
        await super().async_added_to_hass()
        self.coordinator.config_entry.runtime_data.control_entities.append(self)
        self._update_visibility()

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the entity from visibility refreshes."""
        await super().async_will_remove_from_hass()
        entities = self.coordinator.config_entry.runtime_data.control_entities
        if self in entities:
            entities.remove(self)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Update the visibility when the operating mode changes."""
        self._update_visibility()
        super()._handle_coordinator_update()

    @callback
    def refresh_visibility(self) -> None:
        """Refresh the visibility for the current staged mode."""
        self._update_visibility()

    @property
    def native_value(self) -> int | None:
        """Return the current value, preferring staged then telemetry."""
        if self._control_key in self._pending:
            return as_int(self._pending[self._control_key])
        telemetry = self.coordinator.data
        if telemetry is not None:
            value = as_int(lookup(telemetry.values, self._field_key))
            if value is not None:
                return value
        return self._attr_native_value

    async def async_set_native_value(self, value: float) -> None:
        """Stage the new value until the apply button is pressed."""
        numeric = int(value)
        self._pending[self._control_key] = numeric
        self._attr_native_value = numeric
        self.async_write_ha_state()
        if self._is_automation_call:
            await async_apply_pending(self.coordinator)

    @callback
    def _update_visibility(self) -> None:
        """Hide the SoC limits that do not apply to the current mode."""
        if self._control_key not in _VISIBILITY_KEYS or not self.entity_id:
            return
        telemetry = self.coordinator.data
        mode = self._pending.get("mode") or (
            current_mode(telemetry.values) if telemetry is not None else None
        )
        visible_keys = _SOC_VISIBILITY.get(str(mode) if mode else "")
        if visible_keys is None:
            return
        registry = er.async_get(self.hass)
        entry = registry.async_get(self.entity_id)
        if entry is None:
            return
        hidden_by = (
            None
            if self._control_key in visible_keys
            else er.RegistryEntryHider.INTEGRATION
        )
        if entry.hidden_by != hidden_by:
            registry.async_update_entity(self.entity_id, hidden_by=hidden_by)
