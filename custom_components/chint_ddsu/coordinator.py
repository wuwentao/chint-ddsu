"""DataUpdateCoordinator for the Chint DDSU666 energy meter."""

from __future__ import annotations

import inspect
import struct
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from .const import (
    CONF_DEADBANDS,
    CONF_REGISTERS,
    CONF_SLAVE,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DOMAIN,
    LOGGER,
)
from .registers import GROUP_ENERGY, GROUP_EXPORT, GROUP_MEASUREMENT, SENSORS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_FLOAT_REGISTERS = 2  # each value is an IEEE-754 float32 across two registers
_CONNECT_TIMEOUT = 5
_UNSUPPORTED = 0xFFFF  # an all-ones register is treated as "not implemented"

# Device-identity holding registers, read once best-effort on the first poll.
# 0x0001 = firmware version, 0x000B = meter type; read in one block up to 0x000C.
_IDENTITY_START = 0x0000
_IDENTITY_COUNT = 13
_FIRMWARE_OFFSET = 1
_METER_TYPE_OFFSET = 11


def _decode_float(registers: list[int], offset: int) -> float:
    """Decode a big-endian, high-word-first float32 from two registers.

    Version-independent: it does not rely on the pymodbus payload helpers, whose
    API has shifted across 3.x releases.
    """
    high, low = registers[offset], registers[offset + 1]
    return struct.unpack(">f", struct.pack(">HH", high, low))[0]


class DDSU666Coordinator(DataUpdateCoordinator[dict[str, float]]):
    """Poll the meter over Modbus TCP and apply a per-sensor deadband.

    The deadband is the point of this integration: each cycle every reading is
    compared with the value we last published; if it moved less than the sensor's
    threshold the old value is held, so the sensor state does not change and the
    recorder writes no row.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Set up the coordinator from a config entry."""
        self._host: str = entry.data[CONF_HOST]
        self._port: int = entry.data[CONF_PORT]
        self._slave: int = entry.data.get(CONF_SLAVE, DEFAULT_SLAVE)
        self.device_name: str = entry.data.get(CONF_NAME, DEFAULT_NAME)
        scan_interval: int = entry.options.get(
            CONF_SCAN_INTERVAL,
            entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        overrides: dict[str, float] = entry.options.get(CONF_DEADBANDS, {})
        self._deadbands: dict[str, float] = {
            desc.key: float(overrides.get(desc.key, desc.deadband)) for desc in SENSORS
        }
        self._precision: dict[str, int] = {desc.key: desc.precision for desc in SENSORS}
        # Resolve each sensor's register address. Options may retarget a meter
        # with a different layout; unset keys keep the registers.py default.
        reg_overrides: dict[str, int] = entry.options.get(CONF_REGISTERS, {})
        self._addr: dict[str, int] = {
            desc.key: int(reg_overrides.get(desc.key, desc.register))
            for desc in SENSORS
        }
        measurement_addrs = [
            self._addr[desc.key] for desc in SENSORS if desc.group == GROUP_MEASUREMENT
        ]
        # One contiguous read covers every instantaneous sensor; energy/export get
        # their own reads (energy required, export best-effort).
        self._meas_base = min(measurement_addrs)
        self._meas_count = max(measurement_addrs) + _FLOAT_REGISTERS - self._meas_base
        self._energy_addr = next(
            self._addr[desc.key] for desc in SENSORS if desc.group == GROUP_ENERGY
        )
        self._export_addr = next(
            self._addr[desc.key] for desc in SENSORS if desc.group == GROUP_EXPORT
        )
        # Device identity, filled once best-effort on the first poll (see A2).
        self.firmware_version: str | None = None
        self.meter_type: int | None = None
        self.export_supported: bool = False
        self._identity_read = False
        self._client = AsyncModbusTcpClient(
            self._host,
            port=self._port,
            timeout=_CONNECT_TIMEOUT,
        )
        # pymodbus renamed the unit/slave keyword to ``device_id`` in 3.10, and
        # Home Assistant bundles pymodbus on both sides of that split (3.6.x on
        # HA 2024.12, 3.10+ on recent releases). Pick whichever keyword this
        # installed version accepts so a poll never raises TypeError.
        read_params = inspect.signature(
            self._client.read_holding_registers,
        ).parameters
        self.id_kwarg = "device_id" if "device_id" in read_params else "slave"
        self._held: dict[str, float] = {}
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{self._host}",
            update_interval=timedelta(seconds=scan_interval),
        )

    @property
    def unique_id(self) -> str:
        """Stable device identifier (gateway endpoint + slave id)."""
        return f"{self._host}:{self._port}:{self._slave}"

    async def _async_update_data(self) -> dict[str, float]:
        """Read the register blocks, decode them, and apply the deadband."""
        try:
            if not self._client.connected:
                await self._client.connect()
            if not self._client.connected:
                msg = f"Cannot connect to {self._host}:{self._port}"
                raise UpdateFailed(msg)
            if not self._identity_read:
                await self._read_identity()
            measurement = await self._read(self._meas_base, self._meas_count)
            energy = await self._read(self._energy_addr, _FLOAT_REGISTERS)
            export = await self._read_export()
        except ModbusException as err:
            msg = f"Modbus error talking to {self._host}:{self._port}: {err}"
            raise UpdateFailed(msg) from err

        self.export_supported = export is not None
        values: dict[str, float] = {}
        for desc in SENSORS:
            if desc.group == GROUP_ENERGY:
                raw = _decode_float(energy, 0)
            elif desc.group == GROUP_EXPORT:
                if export is None:
                    continue  # leave the sensor unavailable, don't fail the poll
                raw = _decode_float(export, 0)
            else:
                raw = _decode_float(measurement, self._addr[desc.key] - self._meas_base)
            values[desc.key] = self._apply_deadband(desc.key, raw)
        return values

    async def _read(self, address: int, count: int) -> list[int]:
        """Read a block of holding registers, raising UpdateFailed on error."""
        result = await self._client.read_holding_registers(
            address,
            count=count,
            **{self.id_kwarg: self._slave},
        )
        if result.isError():
            msg = f"Modbus read at 0x{address:04X} returned an error: {result}"
            raise UpdateFailed(msg)
        return result.registers

    async def _read_export(self) -> list[int] | None:
        """Read the exported-energy register, returning None when unsupported.

        Kept separate from the required reads: a ModbusException (illegal address
        on an import-only meter), an error response, or an all-ones register
        leaves the export sensor unavailable without failing the rest of the poll.
        """
        try:
            result = await self._client.read_holding_registers(
                self._export_addr,
                count=_FLOAT_REGISTERS,
                **{self.id_kwarg: self._slave},
            )
        except ModbusException:
            return None
        if result.isError():
            return None
        registers = result.registers
        if len(registers) < _FLOAT_REGISTERS or all(
            value == _UNSUPPORTED for value in registers[:_FLOAT_REGISTERS]
        ):
            return None
        return registers

    async def _read_identity(self) -> None:
        """Read firmware version and meter type once, best-effort.

        The read is flagged even on failure so a meter that does not expose the
        identity block is not re-probed every poll. The values stay None when
        unavailable, which DeviceInfo simply omits.
        """
        self._identity_read = True
        try:
            result = await self._client.read_holding_registers(
                _IDENTITY_START,
                count=_IDENTITY_COUNT,
                **{self.id_kwarg: self._slave},
            )
        except ModbusException:
            return
        if result.isError() or len(result.registers) <= _METER_TYPE_OFFSET:
            return
        firmware = result.registers[_FIRMWARE_OFFSET]
        meter_type = result.registers[_METER_TYPE_OFFSET]
        if firmware != _UNSUPPORTED:
            self.firmware_version = str(firmware)
        if meter_type != _UNSUPPORTED:
            self.meter_type = meter_type

    def _apply_deadband(self, key: str, raw: float) -> float:
        """Hold the previous value unless the reading moved past the deadband."""
        previous = self._held.get(key)
        if previous is None or abs(raw - previous) >= self._deadbands[key]:
            self._held[key] = round(raw, self._precision[key])
        return self._held[key]

    async def async_shutdown(self) -> None:
        """Close the Modbus connection when the coordinator stops."""
        await super().async_shutdown()
        self._client.close()


type DDSU666ConfigEntry = ConfigEntry[DDSU666Coordinator]
