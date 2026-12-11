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
    CONF_SLAVE,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DOMAIN,
    LOGGER,
)
from .registers import SENSORS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

# Contiguous holding-register blocks read once per poll: (start address, count).
_BLOCK1_START = 0x2000
_BLOCK1_COUNT = 16  # 0x2000..0x200F (0x200C/0x200D unused but read in one pass)
_BLOCK2_START = 0x4000
_BLOCK2_COUNT = 2  # 0x4000..0x4001

_CONNECT_TIMEOUT = 5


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
        self._id_kwarg = "device_id" if "device_id" in read_params else "slave"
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
        """Read both register blocks, decode them, and apply the deadband."""
        try:
            if not self._client.connected:
                await self._client.connect()
            if not self._client.connected:
                msg = f"Cannot connect to {self._host}:{self._port}"
                raise UpdateFailed(msg)
            block1 = await self._read(_BLOCK1_START, _BLOCK1_COUNT)
            block2 = await self._read(_BLOCK2_START, _BLOCK2_COUNT)
        except ModbusException as err:
            msg = f"Modbus error talking to {self._host}:{self._port}: {err}"
            raise UpdateFailed(msg) from err

        values: dict[str, float] = {}
        for desc in SENSORS:
            if desc.register >= _BLOCK2_START:
                raw = _decode_float(block2, desc.register - _BLOCK2_START)
            else:
                raw = _decode_float(block1, desc.register - _BLOCK1_START)
            values[desc.key] = self._apply_deadband(desc.key, raw)
        return values

    async def _read(self, address: int, count: int) -> list[int]:
        """Read a block of holding registers, raising UpdateFailed on error."""
        result = await self._client.read_holding_registers(
            address,
            count=count,
            **{self._id_kwarg: self._slave},
        )
        if result.isError():
            msg = f"Modbus read at 0x{address:04X} returned an error: {result}"
            raise UpdateFailed(msg)
        return result.registers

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
