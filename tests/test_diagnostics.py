"""Tests for the DDSU666 diagnostics."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_HOST

from custom_components.chint_ddsu.diagnostics import (
    async_get_config_entry_diagnostics,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from tests.common import FakeModbusClient


async def test_diagnostics_redacts_host(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Diagnostics include live data but redact the gateway host."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)

    assert diagnostics["entry_data"][CONF_HOST] == "**REDACTED**"
    assert diagnostics["options"] == {}
    assert diagnostics["data"]["voltage"] == 220.1
