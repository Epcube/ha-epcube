"""Custom types for the EpCube Cloud integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry

from .api import EpCubeApiClient
from .coordinator import EpCubeDataUpdateCoordinator
from .modbus import EpCubeModbusClient


@dataclass
class EpCubeData:
    """Runtime data stored on the config entry."""

    client: EpCubeApiClient
    coordinator: EpCubeDataUpdateCoordinator
    fields: list[dict[str, Any]]

    pending: dict[str, Any] = field(default_factory=dict)
    control_entities: list[Any] = field(default_factory=list)
    modbus: EpCubeModbusClient | None = None
    modbus_fields: list[dict[str, Any]] = field(default_factory=list)
    modbus_host: str | None = None
    modbus_port: int = 502
    modbus_unit_id: int = 1
    modbus_source: str | None = None


type EpCubeConfigEntry = ConfigEntry[EpCubeData]
