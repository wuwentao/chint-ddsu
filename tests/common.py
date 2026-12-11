"""Shared test data and a fake Modbus client for the DDSU666 tests."""

from __future__ import annotations

import struct
from unittest.mock import MagicMock

from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from pymodbus.exceptions import ModbusException

from custom_components.chint_ddsu.const import CONF_SLAVE

# A documentation-range (RFC 5737) address: never a real gateway.
TEST_HOST = "192.0.2.10"
TEST_PORT = 502
TEST_SLAVE = 1
TEST_UNIQUE_ID = f"{TEST_HOST}:{TEST_PORT}:{TEST_SLAVE}"

ENTRY_DATA = {
    CONF_NAME: "DDSU666",
    CONF_HOST: TEST_HOST,
    CONF_PORT: TEST_PORT,
    CONF_SLAVE: TEST_SLAVE,
    CONF_SCAN_INTERVAL: 15,
}

# Known readings used to build the fake register blocks and to assert states.
DEFAULT_READINGS = {
    "voltage": 220.1,
    "current": 1.23,
    "active_power": 0.265,
    "reactive_power": 0.05,
    "apparent_power": 0.27,
    "power_factor": 0.98,
    "frequency": 50.0,
    "total_energy": 12345.67,
}

# Register offsets inside block 1 (base 0x2000); 0x200C/0x200D are unused.
_BLOCK1_OFFSETS = {
    "voltage": 0,
    "current": 2,
    "active_power": 4,
    "reactive_power": 6,
    "apparent_power": 8,
    "power_factor": 10,
    "frequency": 14,
}


def _encode(value: float) -> list[int]:
    """Encode a float into two big-endian, high-word-first registers."""
    return list(struct.unpack(">HH", struct.pack(">f", value)))


def build_blocks(readings: dict[str, float]) -> tuple[list[int], list[int]]:
    """Build the two holding-register blocks the meter would return."""
    block1 = [0] * 16
    for key, offset in _BLOCK1_OFFSETS.items():
        block1[offset : offset + 2] = _encode(readings[key])
    block2 = _encode(readings["total_energy"])
    return block1, block2


class FakeModbusClient:
    """Minimal stand-in for pymodbus ``AsyncModbusTcpClient``."""

    def __init__(self) -> None:
        """Start connected and serving the default readings."""
        self.connected = True
        self.connect_result = True
        self.raise_on_connect = False
        self.raise_on_read = False
        self.read_error = False
        self.closed = False
        self.read_calls: list[tuple[int, int, int]] = []
        self.block1, self.block2 = build_blocks(DEFAULT_READINGS)

    async def connect(self) -> bool:
        """Pretend to open the connection."""
        if self.raise_on_connect:
            raise ModbusException("connect failed")
        self.connected = self.connect_result
        return self.connected

    async def read_holding_registers(
        self,
        address: int,
        *,
        count: int = 1,
        device_id: int = 1,
        no_response_expected: bool = False,
    ) -> MagicMock:
        """Return the register block that covers the requested address."""
        self.read_calls.append((address, count, device_id))
        if self.raise_on_read:
            raise ModbusException("read failed")
        response = MagicMock()
        response.isError.return_value = self.read_error
        response.registers = self.block1 if address < 0x4000 else self.block2
        return response

    def close(self) -> None:
        """Record that the client was closed; pymodbus closes synchronously."""
        self.closed = True


class SlaveKwargFakeModbusClient(FakeModbusClient):
    """Fake client mimicking pre-3.10 pymodbus, whose read used ``slave=``.

    pymodbus renamed this keyword-only argument from ``slave`` to ``device_id``
    in 3.10. The coordinator inspects the signature to pick the right keyword;
    this stand-in exercises the legacy ``slave`` branch.
    """

    async def read_holding_registers(
        self,
        address: int,
        *,
        count: int = 1,
        slave: int = 1,
        no_response_expected: bool = False,
    ) -> MagicMock:
        """Serve the register block using the legacy ``slave`` keyword."""
        self.read_calls.append((address, count, slave))
        if self.raise_on_read:
            raise ModbusException("read failed")
        response = MagicMock()
        response.isError.return_value = self.read_error
        response.registers = self.block1 if address < 0x4000 else self.block2
        return response
