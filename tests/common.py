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
    "export_energy": 2345.67,
}

# Identity block values the fake meter reports (0x0001 firmware, 0x000B type).
IDENTITY_FIRMWARE = 504
IDENTITY_METER_TYPE = 166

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

# Address boundaries the fake uses to pick which block answers a read.
_MEASUREMENT_BASE = 0x2000
_ENERGY_BASE = 0x4000
_EXPORT_BASE = 0x400A


def _encode(value: float) -> list[int]:
    """Encode a float into two big-endian, high-word-first registers."""
    return list(struct.unpack(">HH", struct.pack(">f", value)))


def build_blocks(readings: dict[str, float]) -> tuple[list[int], list[int]]:
    """Build the instantaneous and imported-energy register blocks."""
    block1 = [0] * 16
    for key, offset in _BLOCK1_OFFSETS.items():
        block1[offset : offset + 2] = _encode(readings[key])
    block2 = _encode(readings["total_energy"])
    return block1, block2


def build_identity() -> list[int]:
    """Build the identity block, firmware at offset 1 and meter type at 11."""
    registers = [0] * 13
    registers[1] = IDENTITY_FIRMWARE
    registers[11] = IDENTITY_METER_TYPE
    return registers


class FakeModbusClient:
    """Minimal stand-in for pymodbus ``AsyncModbusTcpClient``."""

    def __init__(self) -> None:
        """Start connected and serving the default readings."""
        self.connected = True
        self.connect_result = True
        self.raise_on_connect = False
        self.raise_on_read = False
        self.read_error = False
        # Per-read failure flags let the best-effort identity and export reads be
        # exercised without failing the required measurement/energy reads.
        self.identity_raise = False
        self.identity_error = False
        self.export_raise = False
        self.export_error = False
        self.closed = False
        self.read_calls: list[tuple[int, int, int]] = []
        self.block1, self.block2 = build_blocks(DEFAULT_READINGS)
        self.block_identity = build_identity()
        self.block_export = _encode(DEFAULT_READINGS["export_energy"])

    async def connect(self) -> bool:
        """Pretend to open the connection."""
        if self.raise_on_connect:
            raise ModbusException("connect failed")
        self.connected = self.connect_result
        return self.connected

    def _registers_for(self, address: int) -> list[int]:
        """Return the register block that answers the requested address."""
        if address < _MEASUREMENT_BASE:
            return self.block_identity
        if address < _ENERGY_BASE:
            return self.block1
        if address < _EXPORT_BASE:
            return self.block2
        return self.block_export

    def _dispatch(self, address: int, count: int, id_value: int) -> MagicMock:
        """Record the call and build the response, honouring the fault flags."""
        self.read_calls.append((address, count, id_value))
        identity = address < _MEASUREMENT_BASE
        export = address >= _EXPORT_BASE
        if (
            self.raise_on_read
            or (identity and self.identity_raise)
            or (export and self.export_raise)
        ):
            raise ModbusException("read failed")
        response = MagicMock()
        response.isError.return_value = (
            self.read_error
            or (identity and self.identity_error)
            or (export and self.export_error)
        )
        response.registers = self._registers_for(address)
        return response

    async def read_holding_registers(
        self,
        address: int,
        *,
        count: int = 1,
        device_id: int = 1,
        no_response_expected: bool = False,
    ) -> MagicMock:
        """Return the register block that covers the requested address."""
        return self._dispatch(address, count, device_id)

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
        return self._dispatch(address, count, slave)
