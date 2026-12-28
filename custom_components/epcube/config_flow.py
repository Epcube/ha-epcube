"""Config flow for the EpCube Cloud integration."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import callback
from homeassistant.helpers import config_entry_oauth2_flow, selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EpCubeConnectionError
from .const import (
    API_PATH_PREFIX,
    BASE_DOMAIN,
    CONF_BASE_URL,
    CONF_DEVICE_SN,
    CONF_MODBUS_HOST,
    CONF_MODBUS_PORT,
    CONF_MODBUS_UNIT_ID,
    CONF_NAME,
    CONF_POLL_INTERVAL,
    DEFAULT_MODBUS_PORT,
    DEFAULT_MODBUS_UNIT_ID,
    DEFAULT_POLL_INTERVAL,
    DOMAIN,
    LOGGER,
    MAX_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
    MODBUS_TIMEOUT,
    OAUTH_AUTHORIZE_URL,
    OAUTH_CLIENT_ID,
    OAUTH_SCOPE,
    OAUTH_TOKEN_URL,
    POLL_INTERVAL_STEP,
)
from .modbus import EpCubeModbusClient


class EpCubeFlowHandler(
    config_entry_oauth2_flow.AbstractOAuth2FlowHandler,
    domain=DOMAIN,
):
    """Config flow to handle EpCube Cloud OAuth2 authentication."""

    DOMAIN = DOMAIN
    VERSION = 1

    _oauth_data: dict[str, Any] | None = None
    _devices: list[dict[str, Any]] | None = None

    @property
    def logger(self):
        """Return logger."""
        return LOGGER

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Extra data appended to the authorize URL."""
        return {"scope": OAUTH_SCOPE}

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Start OAuth2 with a hardcoded public client.

        The client id is fixed to ``homeassistant`` and no client secret is
        used (PKCE public client), so the application-credentials dialog (and
        the implementation picker) is skipped entirely.
        """
        self.flow_impl = config_entry_oauth2_flow.LocalOAuth2ImplementationWithPkce(
            self.hass,
            DOMAIN,
            OAUTH_CLIENT_ID,
            OAUTH_AUTHORIZE_URL,
            OAUTH_TOKEN_URL,
            "",
        )
        return await self.async_step_auth()

    async def async_oauth_create_entry(
        self,
        data: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Create the entry after OAuth, or update an existing entry on reauth."""
        if self.source == SOURCE_REAUTH:
            entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
            assert entry is not None
            self.hass.config_entries.async_update_entry(
                entry,
                data={**entry.data, **data},
            )
            await self.hass.config_entries.async_reload(entry.entry_id)
            return self.async_abort(reason="reauth_successful")

        self._oauth_data = data
        return await self.async_step_device()

    async def async_step_device(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Pick a device from the account's device list.

        The serial number (``sgSn``) is used for telemetry; the ``name`` field
        is used as the friendly display label.
        """
        if self._devices is None:
            try:
                self._devices = await self._async_fetch_devices()
            except Exception:
                LOGGER.exception("Failed to fetch the device list")
                return self.async_abort(reason="cannot_connect")

        if not self._devices:
            return self.async_abort(reason="no_devices")

        if user_input is not None:
            selected = str(user_input[CONF_DEVICE_SN])
            device = next(
                (d for d in self._devices if self._device_sn(d) == selected),
                None,
            )
            if device is None:
                return self.async_abort(reason="no_devices")
            return await self._async_finish(device)

        if len(self._devices) == 1:
            return await self._async_finish(self._devices[0])

        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_DEVICE_SN): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                {
                                    "value": self._device_sn(device),
                                    "label": self._device_name(device),
                                }
                                for device in self._devices
                            ],
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                },
            ),
        )

    async def _async_fetch_devices(self) -> list[dict[str, Any]]:
        """Fetch the account's device list using the freshly issued token."""
        token = (self._oauth_data or {}).get("token", {}).get("access_token")
        if not token:
            return []
        url = f"{BASE_DOMAIN}{API_PATH_PREFIX}/device/list"
        session = async_get_clientsession(self.hass)
        headers = {"Authorization": f"Bearer {token}"}
        if self.hass.config.language:
            headers["Accept-Language"] = self.hass.config.language
        async with asyncio.timeout(15):
            async with session.get(url, headers=headers) as response:
                response.raise_for_status()
                payload = await response.json()

        items: list[Any] | None = None
        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            for key in ("devices", "data", "list", "items", "records"):
                value = payload.get(key)
                if isinstance(value, list):
                    items = value
                    break

        if not items:
            return []
        return [
            device
            for device in items
            if isinstance(device, dict) and self._device_sn(device)
        ]

    @staticmethod
    def _device_sn(device: dict[str, Any]) -> str:
        """Return the serial number (sgSn) of a device entry."""
        return str(
            device.get("sgSn")
            or device.get("sgsn")
            or device.get("device_sn")
            or device.get("sn")
            or ""
        )

    @staticmethod
    def _device_name(device: dict[str, Any]) -> str:
        """Return the friendly name of a device entry (falls back to sgSn)."""
        return str(
            device.get("name")
            or device.get("devName")
            or device.get("deviceName")
            or device.get("sgSn")
            or device.get("sgsn")
            or ""
        )

    async def _async_finish(
        self,
        device: dict[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Create the config entry for the selected device."""
        device_sn = self._device_sn(device)
        name = self._device_name(device)
        await self.async_set_unique_id(device_sn)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name or device_sn,
            data={
                **(self._oauth_data or {}),
                CONF_BASE_URL: BASE_DOMAIN,
                CONF_DEVICE_SN: device_sn,
                CONF_NAME: name,
            },
        )

    async def async_step_reauth(
        self,
        entry_data: Mapping[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Handle a reauth flow."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Confirm reauth and re-run the OAuth2 flow."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> EpCubeOptionsFlow:
        """Return the options flow."""
        return EpCubeOptionsFlow()


class EpCubeOptionsFlow(config_entries.OptionsFlow):
    """Options flow for EpCube Cloud."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        options = self.config_entry.options if user_input is None else user_input
        if user_input is not None:
            host = str(user_input.get(CONF_MODBUS_HOST) or "").strip()
            if host:
                modbus_client = EpCubeModbusClient(
                    host=host,
                    port=int(user_input.get(CONF_MODBUS_PORT, DEFAULT_MODBUS_PORT)),
                    unit_id=int(
                        user_input.get(CONF_MODBUS_UNIT_ID, DEFAULT_MODBUS_UNIT_ID)
                    ),
                    timeout=MODBUS_TIMEOUT,
                )
                try:
                    await modbus_client.async_probe()
                except EpCubeConnectionError:
                    errors["base"] = "cannot_connect"
                finally:
                    await modbus_client.async_close()
            if not errors:
                return self.async_create_entry(data=user_input)

        modbus_info = "not configured (cloud telemetry)"
        runtime_data = getattr(self.config_entry, "runtime_data", None)
        if runtime_data is not None and getattr(runtime_data, "modbus_host", None):
            modbus_info = (
                f"{runtime_data.modbus_host}:{runtime_data.modbus_port} "
                f"(unit {runtime_data.modbus_unit_id})"
            )

        return self.async_show_form(
            step_id="init",
            errors=errors,
            description_placeholders={"modbus_info": modbus_info},
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_POLL_INTERVAL,
                        default=options.get(
                            CONF_POLL_INTERVAL,
                            DEFAULT_POLL_INTERVAL,
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=MIN_POLL_INTERVAL,
                            max=MAX_POLL_INTERVAL,
                            step=POLL_INTERVAL_STEP,
                            mode=selector.NumberSelectorMode.BOX,
                            unit_of_measurement="s",
                        ),
                    ),
                    vol.Optional(
                        CONF_MODBUS_HOST,
                        default=options.get(CONF_MODBUS_HOST, ""),
                    ): selector.TextSelector(),
                    vol.Optional(
                        CONF_MODBUS_PORT,
                        default=options.get(
                            CONF_MODBUS_PORT, DEFAULT_MODBUS_PORT
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=1,
                            max=65535,
                            step=1,
                            mode=selector.NumberSelectorMode.BOX,
                        ),
                    ),
                    vol.Optional(
                        CONF_MODBUS_UNIT_ID,
                        default=options.get(
                            CONF_MODBUS_UNIT_ID, DEFAULT_MODBUS_UNIT_ID
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=1,
                            max=247,
                            step=1,
                            mode=selector.NumberSelectorMode.BOX,
                        ),
                    ),
                },
            ),
        )
