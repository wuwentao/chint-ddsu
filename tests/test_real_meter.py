"""Opt-in end-to-end test against a real DDSU666 meter.

This test is skipped unless ``DDSU666_HOST`` is set, so it never runs in CI and
never contributes to the ``custom_components`` coverage gate. Point it at a
reachable Modbus-TCP gateway (use an IP address; DNS is disabled in the test
harness) to validate decoding against live hardware::

    DDSU666_HOST=192.0.2.10 DDSU666_PORT=502 DDSU666_SLAVE=1 \
        python -m pytest tests/test_real_meter.py -v -s

It exercises the real coordinator and a real ``AsyncModbusTcpClient``, so it
re-enables the sockets that ``pytest-homeassistant-custom-component`` blocks by
default.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest
import pytest_socket
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chint_ddsu.const import CONF_SLAVE, DOMAIN
from custom_components.chint_ddsu.coordinator import DDSU666Coordinator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_HOST = os.environ.get("DDSU666_HOST")

# Plausible single-phase ranges used only to sanity-check live decoding, not to
# assert exact values (a real meter's readings drift every poll).
_VOLTAGE_MIN = 100.0
_VOLTAGE_MAX = 300.0
_FREQUENCY_MIN = 45.0
_FREQUENCY_MAX = 65.0
_PF_MIN = -1.0
_PF_MAX = 1.0

pytestmark = pytest.mark.skipif(
    not _HOST,
    reason="set DDSU666_HOST (and optionally DDSU666_PORT/DDSU666_SLAVE) to run",
)


async def test_real_meter_readings(hass: HomeAssistant) -> None:
    """Decode a live meter and check the core readings land in range."""
    # The harness blocks every socket except 127.0.0.1; allow the real gateway.
    pytest_socket.enable_socket()
    assert _HOST is not None  # narrowed for type checkers; guarded by skipif
    pytest_socket.socket_allow_hosts([_HOST], allow_unix_socket=True)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_NAME: "DDSU666",
            CONF_HOST: _HOST,
            CONF_PORT: int(os.environ.get("DDSU666_PORT", "502")),
            CONF_SLAVE: int(os.environ.get("DDSU666_SLAVE", "1")),
            CONF_SCAN_INTERVAL: 15,
        },
        options={},
    )
    entry.add_to_hass(hass)

    coordinator = DDSU666Coordinator(hass, entry)
    try:
        data = await coordinator._async_update_data()
    finally:
        await coordinator.async_shutdown()

    assert _VOLTAGE_MIN <= data["voltage"] <= _VOLTAGE_MAX
    assert _FREQUENCY_MIN <= data["frequency"] <= _FREQUENCY_MAX
    assert _PF_MIN <= data["power_factor"] <= _PF_MAX
    assert data["total_energy"] >= 0.0

    # Surface what the meter reported so a manual run is self-documenting.
    print("\nDDSU666 live readings:")  # ruff: ignore[print]
    for key, value in sorted(data.items()):
        print(f"  {key}: {value}")  # ruff: ignore[print]
    print(f"  firmware_version: {coordinator.firmware_version}")  # ruff: ignore[print]
    print(f"  meter_type: {coordinator.meter_type}")  # ruff: ignore[print]
    print(f"  export_supported: {coordinator.export_supported}")  # ruff: ignore[print]
