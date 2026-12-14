"""Tests for setup, unload and the options-reload listener."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.chint_ddsu import async_unload_entry
from custom_components.chint_ddsu.const import DOMAIN
from tests.common import IDENTITY_FIRMWARE, TEST_UNIQUE_ID

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from tests.common import FakeModbusClient


async def test_setup_creates_entities(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Setup loads the entry and creates one device with nine sensors."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED

    ent_reg = er.async_get(hass)
    entities = er.async_entries_for_config_entry(ent_reg, config_entry.entry_id)
    assert len(entities) == 9

    voltage_id = ent_reg.async_get_entity_id(
        "sensor",
        DOMAIN,
        f"{TEST_UNIQUE_ID}_voltage",
    )
    assert voltage_id is not None
    voltage_state = hass.states.get(voltage_id)
    assert voltage_state is not None
    assert float(voltage_state.state) == 220.1

    energy_id = ent_reg.async_get_entity_id(
        "sensor",
        DOMAIN,
        f"{TEST_UNIQUE_ID}_total_energy",
    )
    assert energy_id is not None
    energy_state = hass.states.get(energy_id)
    assert energy_state is not None
    assert float(energy_state.state) == 12345.67

    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, config_entry.entry_id)
    assert len(devices) == 1
    assert devices[0].identifiers == {(DOMAIN, TEST_UNIQUE_ID)}
    assert devices[0].manufacturer == "Chint"
    assert devices[0].model == "DDSU666"
    assert devices[0].sw_version == str(IDENTITY_FIRMWARE)


async def test_unload_closes_client(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Unloading the entry closes the Modbus connection."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert mock_coordinator_client.closed is True


async def test_unload_failure_keeps_client(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """When platform unload fails the client is left connected."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        AsyncMock(return_value=False),
    ):
        result = await async_unload_entry(hass, config_entry)

    assert result is False
    assert mock_coordinator_client.closed is False


async def test_options_update_reloads(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Changing options reloads the entry with the new scan interval."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    hass.config_entries.async_update_entry(
        config_entry,
        options={CONF_SCAN_INTERVAL: 45},
    )
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.runtime_data.update_interval == timedelta(seconds=45)


async def test_setup_retry_when_unreachable(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A gateway that never connects puts the entry into retry."""
    mock_coordinator_client.connected = False
    mock_coordinator_client.connect_result = False
    config_entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
