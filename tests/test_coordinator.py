"""Tests for the DDSU666 DataUpdateCoordinator."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chint_ddsu.const import CONF_DEADBANDS, DOMAIN
from custom_components.chint_ddsu.coordinator import DDSU666Coordinator
from tests.common import ENTRY_DATA, TEST_UNIQUE_ID, SlaveKwargFakeModbusClient

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from tests.common import FakeModbusClient


async def test_update_success(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A successful poll decodes every register and batches two reads."""
    config_entry.add_to_hass(hass)
    coordinator = DDSU666Coordinator(hass, config_entry)

    data = await coordinator._async_update_data()

    assert data["voltage"] == 220.1
    assert data["current"] == 1.23
    assert data["active_power"] == 0.265  # kW, native unit (see registers.py)
    assert data["power_factor"] == 0.98
    assert data["frequency"] == 50.0
    assert data["total_energy"] == 12345.67
    # Two batched reads, each carrying the configured Modbus device id.
    assert mock_coordinator_client.read_calls == [(0x2000, 16, 1), (0x4000, 2, 1)]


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
    """A pymodbus exception is surfaced as UpdateFailed."""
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
    """An error response (isError True) fails the update."""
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

    assert coordinator._id_kwarg == "slave"
    assert data["voltage"] == 220.1
    # Both batched reads carried the device id through the legacy keyword.
    assert legacy_client.read_calls == [(0x2000, 16, 1), (0x4000, 2, 1)]
