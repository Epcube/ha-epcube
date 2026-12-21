"""Select platform for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .button import async_apply_pending
from .const import DOMAIN
from .control import lookup
from .entity import EpCubeEntity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import EpCubeDataUpdateCoordinator
    from .data import EpCubeConfigEntry

# Select fields that are sent to the control endpoint.
_CONTROL_SELECT_KEYS = {"mode": "mode"}

# Field keys that should never become entities (derived / removed controls).
_IGNORED_KEYS = {"soc_kind"}

# Entities created by earlier versions that must be removed on upgrade.
_LEGACY_SUFFIXES = ("soc_kind", "reserve_soc")


@callback
def _remove_legacy_entities(hass: HomeAssistant, entry: EpCubeConfigEntry) -> None:
    """Remove entities left behind by earlier versions."""
    registry = er.async_get(hass)
    for platform in ("select", "sensor", "number"):
        for suffix in _LEGACY_SUFFIXES:
            entity_id = registry.async_get_entity_id(
                platform, DOMAIN, f"{entry.entry_id}_{suffix}"
            )
            if entity_id is not None:
                registry.async_remove(entity_id)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up dynamic select entities from the backend field metadata."""
    _remove_legacy_entities(hass, entry)
    coordinator = entry.runtime_data.coordinator
    fields = await entry.runtime_data.client.async_get_fields()
    async_add_entities(
        EpCubeSelect(coordinator, field)
        for field in fields
        if field.get("entity")
        and field.get("kind") == "select"
        and field.get("key") not in _IGNORED_KEYS
    )


class EpCubeSelect(EpCubeEntity, SelectEntity):
    """EpCube Cloud dynamic select class."""

    def __init__(
        self,
        coordinator: EpCubeDataUpdateCoordinator,
        field: dict[str, Any],
    ) -> None:
        """Initialize the select from a field descriptor."""
        super().__init__(coordinator)
        self._field_key = str(field["key"])
        self._attr_name = field.get("name") or self._field_key
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{self._field_key}"
        self._attr_options = [str(option) for option in field.get("options") or []]
        value = field.get("value")
        self._attr_current_option = str(value) if value is not None else None

    @property
    def current_option(self) -> str | None:
        """Return the current option, preferring staged then telemetry."""
        control_key = _CONTROL_SELECT_KEYS.get(self._field_key)
        if control_key is not None and control_key in self._pending:
            return str(self._pending[control_key])
        telemetry = self.coordinator.data
        if telemetry is not None:
            value = lookup(telemetry.values, self._field_key)
            if value is not None and str(value) in self._attr_options:
                return str(value)
        return self._attr_current_option

    async def async_select_option(self, option: str) -> None:
        """Stage a new option until the apply button is pressed."""
        control_key = _CONTROL_SELECT_KEYS.get(self._field_key)
        if control_key is not None:
            self._pending[control_key] = option
        self._attr_current_option = option
        self.async_write_ha_state()
        # Let dependent entities (e.g. the SoC cutoff numbers) refresh their
        # visibility for the staged mode without waiting for the next poll.
        for entity in self.coordinator.config_entry.runtime_data.control_entities:
            entity.refresh_visibility()
        if self._is_automation_call:
            await async_apply_pending(self.coordinator)
