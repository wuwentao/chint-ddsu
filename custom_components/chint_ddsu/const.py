"""Constants for the Chint DDSU666 energy meter integration."""

from __future__ import annotations

import logging
from typing import Final

LOGGER: Final = logging.getLogger(__package__)

DOMAIN: Final = "chint_ddsu"

MANUFACTURER: Final = "Chint"
MODEL: Final = "DDSU666"
DEFAULT_NAME: Final = MODEL

# Connection defaults for the RS485 -> Modbus-TCP gateway.
DEFAULT_PORT: Final = 502
DEFAULT_SLAVE: Final = 1
DEFAULT_SCAN_INTERVAL: Final = 15  # seconds; matches the Home Assistant modbus default

# Config-entry / options keys. Host, port and scan interval reuse the
# homeassistant.const names; only the Modbus slave id and the deadband map are local.
CONF_SLAVE: Final = "slave"
CONF_DEADBANDS: Final = "deadbands"
