"""DataUpdateCoordinator for the EpCube Cloud integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    DeviceTelemetry,
    EpCubeApiError,
    EpCubeAuthError,
    EpCubeRateLimitError,
)
from .const import CONF_DEVICE_SN

if TYPE_CHECKING:
    from .data import EpCubeConfigEntry


class EpCubeDataUpdateCoordinator(DataUpdateCoordinator[DeviceTelemetry]):
    """Class to manage fetching telemetry from the EpCube Cloud backend."""

    config_entry: EpCubeConfigEntry

    async def _async_update_data(self) -> DeviceTelemetry:
        """Update data via the API client or the local Modbus TCP connection."""
        data = self.config_entry.runtime_data
        try:
            if data.modbus is not None:
                values = await data.modbus.async_read_fields(data.modbus_fields)
                telemetry = DeviceTelemetry(
                    device_sn=str(self.config_entry.data.get(CONF_DEVICE_SN, "")),
                    online=True,
                    values=values,
                )
            else:
                telemetry = await data.client.async_get_telemetry()
        except ConfigEntryAuthFailed:
            raise
        except EpCubeAuthError as exception:
            raise ConfigEntryAuthFailed(exception) from exception
        except EpCubeRateLimitError as exception:
            raise UpdateFailed(
                exception,
                retry_after=exception.retry_after,
            ) from exception
        except EpCubeApiError as exception:
            raise UpdateFailed(exception) from exception
        # Fresh telemetry supersedes any value staged on the page.
        self.config_entry.runtime_data.pending.clear()
        return telemetry
