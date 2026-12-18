"""Custom types for the EpCube Cloud integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry

from .api import EpCubeApiClient
from .coordinator import EpCubeDataUpdateCoordinator


@dataclass
class EpCubeData:
    """Runtime data stored on the config entry."""

    client: EpCubeApiClient
    coordinator: EpCubeDataUpdateCoordinator
    fields: list[dict[str, Any]]


type EpCubeConfigEntry = ConfigEntry[EpCubeData]
