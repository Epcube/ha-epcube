"""The EpCube Cloud integration."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import Platform
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    ImplementationUnavailableError,
    UnknownImplementationError,
)
from homeassistant.helpers.config_entry_oauth2_flow import (
    LocalOAuth2ImplementationWithPkce,
    OAuth2Session,
    async_get_config_entry_implementation,
    async_register_implementation,
)

from .api import EpCubeApiClient, EpCubeApiError, EpCubeAuthError, EpCubeConnectionError
from .const import (
    CONF_BASE_URL,
    CONF_DEVICE_SN,
    CONF_MODBUS_HOST,
    CONF_MODBUS_PORT,
    CONF_MODBUS_UNIT_ID,
    CONF_POLL_INTERVAL,
    DEFAULT_MODBUS_PORT,
    DEFAULT_MODBUS_UNIT_ID,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    LOGGER,
    MIN_POLL_INTERVAL,
    MODBUS_TIMEOUT,
    OAUTH_AUTHORIZE_URL,
    OAUTH_CLIENT_ID,
    OAUTH_TOKEN_URL,
)
from .coordinator import EpCubeDataUpdateCoordinator
from .data import EpCubeData
from .modbus import EpCubeModbusClient

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import EpCubeConfigEntry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
) -> bool:
    """Set up this integration using UI."""
    # Register the hardcoded PKCE (public client) implementation so token
    # refresh keeps working even though the app-credentials store is unused.
    async_register_implementation(
        hass,
        DOMAIN,
        LocalOAuth2ImplementationWithPkce(
            hass,
            entry.data.get("auth_implementation") or DOMAIN,
            OAUTH_CLIENT_ID,
            OAUTH_AUTHORIZE_URL,
            OAUTH_TOKEN_URL,
            "",
        ),
    )
    try:
        implementation = await async_get_config_entry_implementation(hass, entry)
    except UnknownImplementationError as exception:
        raise ConfigEntryAuthFailed(
            "OAuth2 credentials unavailable, re-authenticate"
        ) from exception
    except ImplementationUnavailableError as exception:
        raise ConfigEntryNotReady from exception

    oauth_session = OAuth2Session(hass, entry, implementation)

    client = EpCubeApiClient(
        base_url=entry.data[CONF_BASE_URL],
        device_sn=entry.data[CONF_DEVICE_SN],
        oauth_session=oauth_session,
        language=hass.config.language,
    )

    modbus_host = str(entry.options.get(CONF_MODBUS_HOST) or "").strip()
    modbus_port = int(entry.options.get(CONF_MODBUS_PORT, DEFAULT_MODBUS_PORT))
    modbus_unit_id = int(
        entry.options.get(CONF_MODBUS_UNIT_ID, DEFAULT_MODBUS_UNIT_ID)
    )
    modbus_source = "manual" if modbus_host else None
    if not modbus_host:
        try:
            connection = await client.async_get_modbus_connection()
        except EpCubeAuthError as exception:
            raise ConfigEntryAuthFailed from exception
        except EpCubeApiError as exception:
            LOGGER.warning("Failed to fetch Modbus connection info: %s", exception)
            connection = None
        if (
            connection
            and connection.get("enabled", True)
            and connection.get("host")
        ):
            modbus_host = str(connection["host"]).strip()
            modbus_port = int(connection.get("port") or DEFAULT_MODBUS_PORT)
            modbus_unit_id = int(
                connection.get("unitId") or DEFAULT_MODBUS_UNIT_ID
            )
            modbus_source = "cloud"

    modbus_client: EpCubeModbusClient | None = None
    modbus_fields: list[dict[str, Any]] = []
    if modbus_host:
        candidate = EpCubeModbusClient(
            host=modbus_host,
            port=modbus_port,
            unit_id=modbus_unit_id,
            timeout=MODBUS_TIMEOUT,
        )
        try:
            await candidate.async_connect()
        except EpCubeConnectionError as exception:
            LOGGER.warning(
                "Modbus host %s (%s) is not reachable, falling back to cloud telemetry: %s",
                modbus_host,
                modbus_source,
                exception,
            )
            await candidate.async_close()
        else:
            try:
                modbus_fields = await client.async_get_modbus_fields()
            except EpCubeAuthError as exception:
                await candidate.async_close()
                raise ConfigEntryAuthFailed from exception
            except EpCubeApiError as exception:
                await candidate.async_close()
                raise ConfigEntryNotReady from exception
            try:
                await candidate.async_probe(modbus_fields)
            except EpCubeConnectionError as exception:
                LOGGER.warning(
                    "Modbus probe failed for %s (%s), falling back to cloud telemetry: %s",
                    modbus_host,
                    modbus_source,
                    exception,
                )
                await candidate.async_close()
                modbus_fields = []
            else:
                modbus_client = candidate
                LOGGER.debug(
                    "Using Modbus TCP %s:%s unit %s (source: %s)",
                    modbus_host,
                    modbus_port,
                    modbus_unit_id,
                    modbus_source,
                )

    fields: list[dict[str, Any]] = modbus_fields
    if modbus_client is None:
        try:
            fields = await client.async_get_fields()
        except EpCubeAuthError as exception:
            raise ConfigEntryAuthFailed from exception
        except EpCubeApiError as exception:
            raise ConfigEntryNotReady from exception

    poll_seconds = max(
        entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
        MIN_POLL_INTERVAL,
    )
    coordinator = EpCubeDataUpdateCoordinator(
        hass=hass,
        logger=LOGGER,
        name=DOMAIN,
        update_interval=timedelta(seconds=poll_seconds),
        config_entry=entry,
    )
    entry.runtime_data = EpCubeData(
        client=client,
        coordinator=coordinator,
        fields=fields,
        modbus=modbus_client,
        modbus_fields=modbus_fields,
        modbus_host=modbus_host or None,
        modbus_port=modbus_port,
        modbus_unit_id=modbus_unit_id,
        modbus_source=modbus_source,
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        raise
    except Exception as exception:
        raise ConfigEntryNotReady from exception

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_update_listener))

    return True


async def async_update_listener(hass: HomeAssistant, entry: EpCubeConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant,
    entry: EpCubeConfigEntry,
) -> bool:
    """Handle removal of an entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and entry.runtime_data.modbus is not None:
        await entry.runtime_data.modbus.async_close()
    return unloaded
