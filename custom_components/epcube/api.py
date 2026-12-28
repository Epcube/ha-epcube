"""API client for the EpCube Cloud backend."""

from __future__ import annotations

import asyncio
import json
import math
import socket
from contextlib import suppress
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

import aiohttp
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    OAuth2TokenRequestConnectionError,
    OAuth2TokenRequestError,
    OAuth2TokenRequestReauthError,
    OAuth2TokenRequestTransientError,
)
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session

from .const import API_PATH_PREFIX, LOGGER, REQUEST_TIMEOUT


class EpCubeApiError(Exception):
    """Base exception for EpCube Cloud API errors."""

    def __init__(self, message: str, status: int | None = None) -> None:
        """Store the HTTP status code when the error came from a response."""
        super().__init__(message)
        self.status = status


class EpCubeAuthError(EpCubeApiError):
    """Raised when the API returns an authentication error."""


class EpCubeConnectionError(EpCubeApiError):
    """Raised when the API cannot be reached."""


class EpCubeRateLimitError(EpCubeConnectionError):
    """Raised when the API rate-limits us."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        """Store the backoff period requested by the API."""
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class DeviceTelemetry:
    """Telemetry snapshot returned by the cloud backend.

    ``values`` keeps the raw telemetry dict so dynamic field sensors can read
    whichever metrics the backend decides to expose.
    """

    device_sn: str
    online: bool
    values: dict[str, Any]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeviceTelemetry:
        """Build a DeviceTelemetry from an API response dict."""
        return cls(
            device_sn=str(_pick(data, "device_sn", "sgsn", "devId", default="")),
            online=_to_bool(_pick(data, "online", default=True)),
            values=dict(data),
        )


def _pick(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Return the first present, non-None value among the given keys."""
    for key in keys:
        value = data.get(key)
        if value is not None:
            return value
    return default


def _to_bool(value: Any) -> bool:
    """Coerce common representations of a boolean."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _parse_retry_after(response: aiohttp.ClientResponse) -> int:
    """Return the backoff period (whole seconds) from the Retry-After header."""
    value: float | None = None
    retry_after = response.headers.get("Retry-After")
    if retry_after is not None:
        with suppress(ValueError):
            value = float(retry_after)
    if value is not None and math.isfinite(value) and value >= 0:
        return math.ceil(value)
    return 60


async def _verify_response_or_raise(response: aiohttp.ClientResponse) -> None:
    """Raise a typed error when the response indicates a problem."""
    if response.status in (401, 403):
        raise EpCubeAuthError("Invalid credentials")
    if response.status == HTTPStatus.TOO_MANY_REQUESTS:
        raise EpCubeRateLimitError(
            "Rate limited by the API",
            retry_after=_parse_retry_after(response),
        )
    if response.status >= 400:
        detail = ""
        with suppress(Exception):
            detail = (await response.text())[:500]
        message = f"Server returned HTTP {response.status}"
        if detail:
            message = f"{message}: {detail}"
        raise EpCubeApiError(message, status=response.status)


class EpCubeApiClient:
    """Async client for the EpCube Cloud REST API, authenticated via OAuth2."""

    def __init__(
        self,
        base_url: str,
        device_sn: str,
        oauth_session: OAuth2Session,
        language: str | None = None,
    ) -> None:
        """Initialize the client."""
        self._base_url = base_url.rstrip("/")
        self._device_sn = device_sn
        self._oauth_session = oauth_session
        self._language = language
        self._fields: list[dict[str, Any]] | None = None

    async def async_get_telemetry(self) -> DeviceTelemetry:
        """Fetch the latest telemetry snapshot for the device."""
        url = f"{self._base_url}{API_PATH_PREFIX}/device/{self._device_sn}/telemetry"
        data = await self._request("get", url)
        return DeviceTelemetry.from_dict(data)

    async def async_get_fields(self) -> list[dict[str, Any]]:
        """Fetch the field metadata describing the device's metrics."""
        if self._fields is not None:
            return self._fields
        url = f"{self._base_url}{API_PATH_PREFIX}/telemetry/{self._device_sn}/fields"
        data = await self._request("get", url)
        fields: list[dict[str, Any]] = []
        if isinstance(data, list):
            fields = data
        elif isinstance(data, dict):
            for key in ("fields", "data", "list", "items"):
                value = data.get(key)
                if isinstance(value, list):
                    fields = value
                    break
        self._fields = [f for f in fields if isinstance(f, dict) and f.get("key")]
        return self._fields

    async def async_get_modbus_fields(self) -> list[dict[str, Any]]:
        """Fetch the field metadata including Modbus TCP points."""
        url = f"{self._base_url}{API_PATH_PREFIX}/modbus/{self._device_sn}/fields"
        data = await self._request("get", url)
        fields: list[dict[str, Any]] = []
        if isinstance(data, list):
            fields = data
        elif isinstance(data, dict):
            for key in ("fields", "data", "list", "items"):
                value = data.get(key)
                if isinstance(value, list):
                    fields = value
                    break
        return [f for f in fields if isinstance(f, dict) and f.get("key")]

    async def async_get_modbus_connection(self) -> dict[str, Any] | None:
        """Fetch the device's local Modbus TCP connection info, if available."""
        url = f"{self._base_url}{API_PATH_PREFIX}/modbus/{self._device_sn}/connection"
        try:
            data = await self._request("get", url)
        except EpCubeApiError as exception:
            # Endpoint not deployed yet or not configured for this device.
            if exception.status == 404:
                return None
            raise
        return data if isinstance(data, dict) else None

    async def async_set_control(self, payload: dict[str, Any]) -> None:
        """Send a control request (mode / SoC limits) to the device."""
        url = f"{self._base_url}{API_PATH_PREFIX}/device/{self._device_sn}/control"
        LOGGER.debug("Sending control request: %s", payload)
        await self._request("post", url, json_data=payload)

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json_data: dict[str, Any] | None = None,
    ) -> Any:
        """Perform an OAuth2-authenticated request and return the parsed response."""
        headers: dict[str, str] = {}
        if self._language:
            headers["Accept-Language"] = self._language
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._oauth_session.async_request(
                    method,
                    url,
                    json=json_data,
                    headers=headers,
                )
                await _verify_response_or_raise(response)
                if response.status == HTTPStatus.NO_CONTENT:
                    return {}
                text = await response.text()
                if not text.strip():
                    return {}
                try:
                    return json.loads(text)
                except ValueError as exception:
                    raise EpCubeApiError(
                        f"Invalid JSON response: {text[:200]}"
                    ) from exception
        except ConfigEntryAuthFailed:
            raise
        except OAuth2TokenRequestReauthError as exception:
            raise ConfigEntryAuthFailed(
                f"OAuth2 token refresh failed - {exception}"
            ) from exception
        except (
            OAuth2TokenRequestConnectionError,
            OAuth2TokenRequestTransientError,
        ) as exception:
            raise EpCubeConnectionError(
                f"OAuth2 token refresh failed - {exception}"
            ) from exception
        except OAuth2TokenRequestError as exception:
            raise EpCubeApiError(
                f"OAuth2 token refresh failed - {exception}"
            ) from exception
        except EpCubeApiError:
            raise
        except TimeoutError as exception:
            raise EpCubeConnectionError(
                f"Timeout error fetching information - {exception}"
            ) from exception
        except (aiohttp.ClientError, socket.gaierror) as exception:
            raise EpCubeConnectionError(
                f"Error fetching information - {exception}"
            ) from exception
        except Exception as exception:  # pylint: disable=broad-except
            raise EpCubeApiError(
                f"Something really wrong happened! - {exception}"
            ) from exception
