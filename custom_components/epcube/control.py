"""Shared control helpers for the EpCube Cloud integration."""

from __future__ import annotations

from typing import Any

_MODE_ALIASES = ("mode", "workMode", "currentMode")

_MODE_SOC_KEYS: dict[str, tuple[str, ...]] = {
    "selfConsumption": ("dischargeSoc",),
    "backup": ("chargeSoc",),
    "dynamicPrice": ("chargeSoc", "dischargeSoc"),
}


def to_camel(snake: str) -> str:
    """Convert ``reserve_soc`` to ``reserveSoc`` (no-op for camelCase)."""
    head, *rest = snake.split("_")
    return head + "".join(part.capitalize() for part in rest)


def lookup(values: dict[str, Any], key: str) -> Any:
    """Return a telemetry value by field key, with a camelCase fallback."""
    if key in values:
        return values[key]
    return values.get(to_camel(key))


def current_mode(values: dict[str, Any]) -> str | None:
    """Return the current operating mode from the telemetry values."""
    for key in _MODE_ALIASES:
        value = values.get(key)
        if value:
            return str(value)
    return None


def control_key_for(field_key: str) -> str:
    """Return the control payload key for a SoC field.

    The backend receives ``chargeSoc`` / ``dischargeSoc``; ``reserveSoc`` is
    kept server-side for future use but is not consumed by the control API.
    """
    return to_camel(field_key)


def mode_soc_keys(mode: str) -> tuple[str, ...]:
    """Return the SoC keys that apply to an operating mode."""
    return _MODE_SOC_KEYS.get(mode, ())


def build_control_payload(
    pending: dict[str, Any],
    values: dict[str, Any],
) -> dict[str, Any]:
    """Build a control payload from staged values, falling back to telemetry."""
    mode = pending.get("mode") or current_mode(values)
    if not mode:
        return {}
    payload: dict[str, Any] = {"mode": str(mode)}
    for key in mode_soc_keys(str(mode)):
        value = pending.get(key)
        if value is None:
            value = as_int(lookup(values, key))
        if value is not None:
            payload[key] = value
    return payload


def as_int(value: Any) -> int | None:
    """Coerce a telemetry value to an integer."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
