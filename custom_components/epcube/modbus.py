"""Modbus TCP transport for the EpCube integration."""

from __future__ import annotations

import struct
from typing import Any

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from .api import EpCubeApiError, EpCubeConnectionError
from .const import LOGGER, MODBUS_MAX_BLOCK, MODBUS_PROBE_ADDRESS
from .control import to_camel

# dataType -> (struct format, register count)
_DATA_TYPES: dict[str, tuple[str, int]] = {
    "u16": (">H", 1),
    "s16": (">h", 1),
    "u32": (">I", 2),
    "s32": (">i", 2),
    "f32": (">f", 2),
    "float32": (">f", 2),
    "u64": (">Q", 4),
    "s64": (">q", 4),
    "f64": (">d", 4),
    "float64": (">d", 4),
}


def _parse_factor(point: dict[str, Any]) -> float:
    """Parse a point's factor into a multiplier (1.0 when not numeric)."""
    raw = point.get("factor")
    if raw is None:
        return 1.0
    try:
        value = float(str(raw))
    except (TypeError, ValueError):
        return 1.0
    return value if value else 1.0


def _parse_transform(transform: str | None) -> tuple[str, float] | None:
    """Parse a field transform such as ``value*10`` or ``bit:6``."""
    if not transform:
        return None
    text = transform.strip().lower()
    try:
        if text.startswith("bit:"):
            return ("bit", float(text[4:]))
        if text.startswith("value*"):
            return ("mul", float(text[6:]))
        if text.startswith("value/"):
            return ("div", float(text[6:]))
    except ValueError:
        return None
    return None


def _apply_transform(value: Any, transform: str | None) -> Any:
    """Apply a read transform to a numeric value."""
    parsed = _parse_transform(transform)
    if parsed is None:
        return value
    kind, number = parsed
    if kind == "bit":
        return (int(value) >> int(number)) & 1
    if kind == "mul":
        return value * number
    return value / number if number else value


def _point_register_count(point: dict[str, Any], field_type: str) -> int:
    """Return how many registers a point occupies."""
    start = int(point.get("addrStart") or 0)
    end = int(point.get("addrEnd") or start)
    span = max(end - start + 1, 1)
    if field_type == "string":
        return span
    data_type = str(point.get("dataType") or "u16").lower()
    _, count = _DATA_TYPES.get(data_type, (">H", 1))
    return max(count, 1)


def _decode_ascii(registers: list[int]) -> str:
    """Decode big-endian registers as a NUL-terminated ASCII string."""
    raw = b"".join(struct.pack(">H", register & 0xFFFF) for register in registers)
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()


def _decode_point(point: dict[str, Any], field_type: str, registers: list[int]) -> Any:
    """Decode a point's registers into its raw value."""
    if field_type == "string" and len(registers) > 1:
        return _decode_ascii(registers)
    data_type = str(point.get("dataType") or "u16").lower()
    fmt, count = _DATA_TYPES.get(data_type, (">H", 1))
    if len(registers) < count:
        return None
    packed = struct.pack(f">{count}H", *(register & 0xFFFF for register in registers[:count]))
    return struct.unpack(fmt, packed)[0]


def _coerce_field_type(field_type: str | None, value: Any) -> Any:
    """Coerce a decoded value to the field's declared type."""
    if value is None:
        return None
    if field_type == "boolean":
        return bool(value)
    if field_type == "integer":
        try:
            return int(round(float(value)))
        except (TypeError, ValueError):
            return None
    if field_type == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    if field_type == "string":
        return str(value)
    return value


def _decode_field(field: dict[str, Any], registers: dict[int, int]) -> Any:
    """Decode one field from the registers collected for the poll."""
    field_type = str(field.get("type") or "")
    values: list[Any] = []
    for point in field.get("readPoints") or []:
        if not isinstance(point, dict):
            continue
        start = int(point.get("addrStart") or 0)
        count = _point_register_count(point, field_type)
        block = [registers.get(start + offset) for offset in range(count)]
        if any(register is None for register in block):
            continue
        raw = _decode_point(point, field_type, [int(register) for register in block])
        if raw is None:
            continue
        if isinstance(raw, str):
            value = raw
        elif field.get("transform"):
            value = _apply_transform(raw, field.get("transform"))
        else:
            factor = _parse_factor(point)
            value = raw * factor if factor != 1.0 else raw
        values.append(value)

    if not values:
        return None

    aggregate = field.get("aggregate")
    if aggregate == "sum":
        value = sum(values)
    elif aggregate == "max":
        value = max(values)
    else:
        value = values[0]

    enum_map = field.get("enumMap")
    if isinstance(enum_map, dict) and not isinstance(value, str):
        enum_key = (
            str(int(value))
            if isinstance(value, (int, float)) and float(value).is_integer()
            else str(value)
        )
        value = enum_map.get(enum_key, value)

    return _coerce_field_type(field_type, value)


def _merge_blocks(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge (start, count) ranges into contiguous read blocks."""
    blocks: list[tuple[int, int]] = []
    for start, count in sorted(ranges):
        end = start + count - 1
        if blocks:
            block_start, block_end = blocks[-1]
            merged_end = max(block_end, end)
            if start <= block_end + 1 and merged_end - block_start + 1 <= MODBUS_MAX_BLOCK:
                blocks[-1] = (block_start, merged_end)
                continue
        blocks.append((start, end))
    return [(start, end - start + 1) for start, end in blocks]


def _find_field(fields: list[dict[str, Any]], payload_key: str) -> dict[str, Any] | None:
    """Find a field by key, accepting snake_case and camelCase spellings."""
    target = to_camel(payload_key)
    for field in fields:
        key = str(field.get("key") or "")
        if key == payload_key or to_camel(key) == target:
            return field
    return None


def _encode_field_value(
    field: dict[str, Any],
    point: dict[str, Any],
    value: Any,
) -> list[int]:
    """Encode a semantic value into the registers for a write point."""
    enum_map = field.get("enumMap")
    if isinstance(enum_map, dict) and isinstance(value, str):
        reverse = {semantic: raw for raw, semantic in enum_map.items()}
        if value in reverse:
            value = reverse[value]

    numeric = float(value)
    parsed = _parse_transform(field.get("transform"))
    if parsed is not None:
        kind, number = parsed
        if kind == "mul":
            numeric = numeric / number
        elif kind == "div":
            numeric = numeric * number
        else:
            raise EpCubeApiError("Cannot write a bit-transformed field")
    else:
        numeric = numeric / _parse_factor(point)
    data_type = str(point.get("dataType") or "u16").lower()
    fmt, count = _DATA_TYPES.get(data_type, (">H", 1))
    if data_type in ("f32", "float32", "f64", "float64"):
        return list(struct.unpack(f">{count}H", struct.pack(fmt, numeric)))
    integer = int(round(numeric))
    if count == 1:
        return [integer & 0xFFFF]
    raw = integer.to_bytes(count * 2, "big", signed=integer < 0)
    return list(struct.unpack(f">{count}H", raw))


class EpCubeModbusClient:
    """Async Modbus TCP client that reads and writes the mapped points."""

    def __init__(self, host: str, port: int, unit_id: int, timeout: float) -> None:
        """Initialize the Modbus client."""
        self._host = host
        self._port = port
        self._unit_id = unit_id
        self._timeout = timeout
        self._client: AsyncModbusTcpClient | None = None

    async def async_connect(self) -> None:
        """Connect to the device if not already connected."""
        if self._client is None:
            self._client = AsyncModbusTcpClient(
                self._host, port=self._port, timeout=self._timeout
            )
        if self._client.connected:
            return
        if not await self._client.connect():
            LOGGER.warning(
                "Modbus TCP connection to %s:%s (unit %s) failed; the device IP may "
                "have changed (DHCP). Use a static IP/DHCP reservation or update the "
                "Modbus host in the integration options",
                self._host,
                self._port,
                self._unit_id,
            )
            self._close()
            raise EpCubeConnectionError(
                f"Cannot connect to Modbus TCP {self._host}:{self._port}"
            )

    async def async_probe(self, fields: list[dict[str, Any]] | None = None) -> None:
        """Verify the connection by reading one mapped point."""
        await self.async_connect()
        client = self._client
        assert client is not None
        address = MODBUS_PROBE_ADDRESS
        count = 1
        for field in fields or []:
            points = field.get("readPoints") or []
            if not points or not isinstance(points[0], dict):
                continue
            point = points[0]
            address = int(point.get("addrStart") or address)
            count = _point_register_count(point, str(field.get("type") or ""))
            break
        try:
            response = await client.read_holding_registers(
                address,
                count=count,
                device_id=self._unit_id,
            )
        except ModbusException as exception:
            self._close()
            raise EpCubeConnectionError(
                f"Modbus probe failed: {exception}"
            ) from exception
        if response.isError():
            self._close()
            raise EpCubeConnectionError(
                f"Modbus probe failed at {hex(address)}: {response}"
            )

    def _close(self) -> None:
        """Close the underlying client."""
        if self._client is not None:
            self._client.close()
            self._client = None

    async def async_close(self) -> None:
        """Close the connection."""
        self._close()

    async def async_read_fields(self, fields: list[dict[str, Any]]) -> dict[str, Any]:
        """Read all mapped points and return values keyed by field key."""
        await self.async_connect()
        client = self._client
        assert client is not None

        ranges: list[tuple[int, int]] = []
        for field in fields:
            for point in field.get("readPoints") or []:
                if not isinstance(point, dict):
                    continue
                start = int(point.get("addrStart") or 0)
                count = _point_register_count(point, str(field.get("type") or ""))
                ranges.append((start, count))

        registers: dict[int, int] = {}
        try:
            for block_start, block_count in _merge_blocks(ranges):
                response = await client.read_holding_registers(
                    block_start,
                    count=block_count,
                    device_id=self._unit_id,
                )
                if response.isError():
                    raise EpCubeConnectionError(
                        f"Modbus read failed at {hex(block_start)}: {response}"
                    )
                for offset, register in enumerate(response.registers):
                    registers[block_start + offset] = register
        except ModbusException as exception:
            self._close()
            raise EpCubeConnectionError(
                f"Modbus read failed: {exception}"
            ) from exception

        values: dict[str, Any] = {}
        for field in fields:
            key = field.get("key")
            if not key:
                continue
            values[str(key)] = _decode_field(field, registers)
        return values

    async def async_write_fields(
        self,
        fields: list[dict[str, Any]],
        payload: dict[str, Any],
    ) -> None:
        """Write control payload values to their mapped write points."""
        await self.async_connect()
        client = self._client
        assert client is not None
        try:
            for payload_key, value in payload.items():
                field = _find_field(fields, str(payload_key))
                if field is None:
                    continue
                point = field.get("writePoint")
                if not isinstance(point, dict):
                    raise EpCubeApiError(
                        f"Field {field.get('key')} has no write point"
                    )
                registers = _encode_field_value(field, point, value)
                response = await client.write_registers(
                    int(point.get("addrStart") or 0),
                    registers,
                    device_id=self._unit_id,
                )
                if response.isError():
                    raise EpCubeApiError(
                        f"Modbus write failed for {field.get('key')}: {response}"
                    )
        except ModbusException as exception:
            self._close()
            raise EpCubeConnectionError(
                f"Modbus write failed: {exception}"
            ) from exception
