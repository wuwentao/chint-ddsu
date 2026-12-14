"""Tests for the DDSU666 DataUpdateCoordinator."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chint_ddsu.const import (
    CONF_DEADBANDS,
    CONF_REGISTERS,
    DOMAIN,
)
from custom_components.chint_ddsu.coordinator import DDSU666Coordinator
from tests.common import (
    ENTRY_DATA,
    IDENTITY_FIRMWARE,
    IDENTITY_METER_TYPE,
    TEST_UNIQUE_ID,
    SlaveKwargFakeModbusClient,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from tests.common import FakeModbusClient

# The reads a first poll makes in order: identity (once), measurement, energy, export.
_FIRST_POLL_READS = [
    (0x0000, 13, 1),
    (0x2000, 16, 1),
    (0x4000, 2, 1),
    (0x400A, 2, 1),
]


async def test_update_success(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A successful poll decodes every register and reads each block in order."""
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert data["voltage"] == 220.1
    assert data["current"] == 1.23
    assert data["active_power"] == 0.265  # kW, native unit (see registers.py)
    assert data["power_factor"] == 0.98
    assert data["frequency"] == 50.0
    assert data["total_energy"] == 12345.67
    assert data["export_energy"] == 2345.67
    assert coordinator.export_supported is True
    # Identity once, then the measurement, energy and export reads, each carrying
    # the configured Modbus device id.
    assert mock_coordinator_client.read_calls == _FIRST_POLL_READS


async def test_update_connects_when_disconnected(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """The coordinator opens the connection when the client starts closed."""
    mock_coordinator_client.connected = False
    mock_coordinator_client.connect_result = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert mock_coordinator_client.connected is True
    assert data["voltage"] == 220.1


async def test_update_raises_when_cannot_connect(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A connection that never comes up fails the update."""
    mock_coordinator_client.connected = False
    mock_coordinator_client.connect_result = False
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_update_raises_on_modbus_error(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A pymodbus exception on a required read is surfaced as UpdateFailed."""
    mock_coordinator_client.raise_on_read = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_update_raises_on_error_response(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """An error response (isError True) on a required read fails the update."""
    mock_coordinator_client.read_error = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


async def test_apply_deadband_holds_then_crosses(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """The deadband rounds first, holds small moves, and updates on a cross."""
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    assert coordinator._apply_deadband("voltage", 220.12) == 220.1  # first, rounded
    assert coordinator._apply_deadband("voltage", 220.30) == 220.1  # within 0.5, held
    assert coordinator._apply_deadband("voltage", 221.00) == 221.0  # moved >= 0.5


async def test_options_override_scan_and_deadbands(
    hass: HomeAssistant,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Options override the scan interval and selected deadbands."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=dict(ENTRY_DATA),
        options={CONF_SCAN_INTERVAL: 30, CONF_DEADBANDS: {"voltage": 2.0}},
        unique_id=TEST_UNIQUE_ID,
    )
    entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, entry)

    assert coordinator.update_interval == timedelta(seconds=30)
    assert coordinator._deadbands["voltage"] == 2.0
    assert coordinator._deadbands["current"] == 0.02  # default preserved


async def test_register_overrides_redirect_reads(
    hass: HomeAssistant,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A register-address override moves the energy and export reads."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=dict(ENTRY_DATA),
        options={CONF_REGISTERS: {"total_energy": 0x4004, "export_energy": 0x400E}},
        unique_id=TEST_UNIQUE_ID,
    )
    entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, entry)

    data = await coordinator._async_update_data()

    assert data["total_energy"] == 12345.67
    assert data["export_energy"] == 2345.67
    assert mock_coordinator_client.read_calls == [
        (0x0000, 13, 1),
        (0x2000, 16, 1),
        (0x4004, 2, 1),
        (0x400E, 2, 1),
    ]


async def test_unique_id_and_shutdown(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """unique_id is the endpoint, and shutdown closes the client."""
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    assert coordinator.unique_id == TEST_UNIQUE_ID

    await coordinator.async_shutdown()
    assert mock_coordinator_client.closed is True


async def test_identity_read_populates_device_fields(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """The one-time identity read fills firmware version and meter type."""
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    await coordinator._async_update_data()

    assert coordinator.firmware_version == str(IDENTITY_FIRMWARE)
    assert coordinator.meter_type == IDENTITY_METER_TYPE

    # A second poll does not re-probe the identity block.
    mock_coordinator_client.read_calls.clear()
    await coordinator._async_update_data()
    assert all(
        address != 0x0000 for address, _, _ in mock_coordinator_client.read_calls
    )


async def test_identity_read_error_response_leaves_none(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """An identity error response leaves firmware/meter type unset."""
    mock_coordinator_client.identity_error = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    await coordinator._async_update_data()

    assert coordinator.firmware_version is None
    assert coordinator.meter_type is None


async def test_identity_read_exception_leaves_none(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A pymodbus exception on the identity read is swallowed best-effort."""
    mock_coordinator_client.identity_raise = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    await coordinator._async_update_data()

    assert coordinator.firmware_version is None


async def test_identity_read_short_block_leaves_none(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """An identity block too short to reach the meter type is ignored."""
    mock_coordinator_client.block_identity = [0, 0, 0, 0, 0]
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    await coordinator._async_update_data()

    assert coordinator.firmware_version is None
    assert coordinator.meter_type is None


async def test_identity_read_unsupported_values_skipped(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """All-ones identity registers are treated as not implemented."""
    unsupported = [0] * 13
    unsupported[1] = 0xFFFF
    unsupported[11] = 0xFFFF
    mock_coordinator_client.block_identity = unsupported
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    await coordinator._async_update_data()

    assert coordinator.firmware_version is None
    assert coordinator.meter_type is None


async def test_export_unavailable_on_error_response(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """An export error response leaves the sensor out without failing the poll."""
    mock_coordinator_client.export_error = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert "export_energy" not in data
    assert coordinator.export_supported is False
    assert data["total_energy"] == 12345.67  # required reads still succeed


async def test_export_unavailable_on_exception(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A pymodbus exception on the export read is swallowed best-effort."""
    mock_coordinator_client.export_raise = True
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert "export_energy" not in data
    assert data["voltage"] == 220.1


async def test_export_unavailable_when_all_ones(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """All-ones export registers mean the meter does not implement export."""
    mock_coordinator_client.block_export = [0xFFFF, 0xFFFF]
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert "export_energy" not in data


async def test_export_unavailable_when_short(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A short export response is treated as unavailable."""
    mock_coordinator_client.block_export = [0]
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert "export_energy" not in data


async def test_update_uses_slave_kwarg_on_legacy_pymodbus(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """On pre-3.10 pymodbus the coordinator uses the legacy ``slave`` keyword."""
    config_entry.add_to_hass(hass)
    legacy_client = SlaveKwargFakeModbusClient()
    with patch(
        "custom_components.chint_ddsu.coordinator.AsyncModbusTcpClient",
        return_value=legacy_client,
    ):
        coordinator = DDSU666Coordinator(hass, config_entry)
        data = await coordinator._async_update_data()

    assert coordinator.id_kwarg == "slave"
    assert data["voltage"] == 220.1
    # Every read carried the device id through the legacy keyword.
    assert legacy_client.read_calls == _FIRST_POLL_READS
