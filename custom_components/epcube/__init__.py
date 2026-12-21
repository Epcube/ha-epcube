"""The EpCube Cloud integration."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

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

from .api import EpCubeApiClient, EpCubeApiError, EpCubeAuthError
from .const import (
    CONF_BASE_URL,
    CONF_DEVICE_SN,
    CONF_POLL_INTERVAL,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    LOGGER,
    MIN_POLL_INTERVAL,
    OAUTH_AUTHORIZE_URL,
    OAUTH_CLIENT_ID,
    OAUTH_TOKEN_URL,
)
from .coordinator import EpCubeDataUpdateCoordinator
from .data import EpCubeData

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
        fields=[],
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        raise
    except Exception as exception:
        raise ConfigEntryNotReady from exception

    try:
        entry.runtime_data.fields = await client.async_get_fields()
    except EpCubeAuthError as exception:
        raise ConfigEntryAuthFailed from exception
    except EpCubeApiError as exception:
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
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
