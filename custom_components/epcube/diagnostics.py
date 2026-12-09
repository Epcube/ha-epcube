"""Diagnostics support for the EpCube Cloud integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .data import EpCubeData

_SENSITIVE_TOKEN_FIELDS = {"access_token", "refresh_token", "id_token"}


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


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    data: EpCubeData = entry.runtime_data
    return {
        "config_entry": {
            "title": entry.title,
            "unique_id": entry.unique_id,
            "data": _redact_entry_data(dict(entry.data)),
            "options": dict(entry.options),
        },
        "telemetry": asdict(data.coordinator.data) if data.coordinator.data else None,
    }
