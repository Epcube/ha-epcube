"""Diagnostics support for the EpCube Cloud integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .data import EpCubeData

_SENSITIVE_TOKEN_FIELDS = {"access_token", "refresh_token", "id_token"}
_SENSITIVE_FIELDS = {
    "device_sn",
    "devId",
    "sgsn",
    "sgSn",
    "title",
    "unique_id",
}


def _redact_entry_data(data: dict[str, Any]) -> dict[str, Any]:
    """Redact OAuth2 tokens from the config entry data."""
    redacted = dict(data)
    token = redacted.get("token")
    if isinstance(token, dict):
        redacted["token"] = {
            key: ("**REDACTED**" if key in _SENSITIVE_TOKEN_FIELDS else value)
            for key, value in token.items()
        }
    return redacted


def _redact(data: Any, keys: set[str]) -> Any:
    """Recursively redact sensitive keys from diagnostics data."""
    if isinstance(data, dict):
        return {
            key: ("**REDACTED**" if key in keys else _redact(value, keys))
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [_redact(item, keys) for item in data]
    return data


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data: EpCubeData = entry.runtime_data
    telemetry = asdict(data.coordinator.data) if data.coordinator.data else None
    return _redact(
        {
            "config_entry": {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": _redact_entry_data(dict(entry.data)),
                "options": dict(entry.options),
            },
            "telemetry": telemetry,
        },
        _SENSITIVE_FIELDS,
    )
