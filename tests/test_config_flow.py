"""Tests for the DDSU666 config and options flow."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chint_ddsu.const import CONF_DEADBANDS, CONF_REGISTERS, DOMAIN
from custom_components.chint_ddsu.registers import SENSORS
from tests.common import ENTRY_DATA

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from tests.common import FakeModbusClient


async def test_user_flow_success(
    hass: HomeAssistant,
    mock_config_flow_client: FakeModbusClient,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """A reachable gateway creates the config entry and loads it."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    # Completing the step creates the entry, which Home Assistant then sets up;
    # ``mock_coordinator_client`` patches that setup's client so no real socket
    # is opened and the entry reaches the LOADED state.
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        dict(ENTRY_DATA),
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DDSU666"
    assert result["data"] == dict(ENTRY_DATA)
    assert mock_config_flow_client.closed is True

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].state is config_entries.ConfigEntryState.LOADED


async def test_user_flow_cannot_connect(
    hass: HomeAssistant,
    mock_config_flow_client: FakeModbusClient,
) -> None:
    """A gateway that does not come up shows a cannot_connect error."""
    mock_config_flow_client.connect_result = False
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        dict(ENTRY_DATA),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_connect_exception(
    hass: HomeAssistant,
    mock_config_flow_client: FakeModbusClient,
) -> None:
    """A pymodbus exception while probing is treated as cannot_connect."""
    mock_config_flow_client.raise_on_connect = True
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        dict(ENTRY_DATA),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    assert mock_config_flow_client.closed is True


async def test_user_flow_already_configured(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """A duplicate endpoint aborts the flow before probing."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        dict(ENTRY_DATA),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """The options flow shows the form and stores scan interval + deadbands."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    user_input: dict[str, float] = {CONF_SCAN_INTERVAL: 20}
    for description in SENSORS:
        user_input[description.key] = description.deadband
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input,
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_SCAN_INTERVAL] == 20
    assert result["data"][CONF_DEADBANDS]["voltage"] == 0.5


async def test_options_flow_register_override(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """The options flow stores per-sensor register-address overrides."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)

    user_input: dict[str, float] = {CONF_SCAN_INTERVAL: 15}
    for description in SENSORS:
        user_input[description.key] = description.deadband
        user_input[f"reg_{description.key}"] = description.register
    # Point the imported-energy read at an alternative register.
    user_input["reg_total_energy"] = 0x4004

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        user_input,
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    registers = result["data"][CONF_REGISTERS]
    assert registers["total_energy"] == 0x4004
    # An untouched field keeps the sensor's documented default address.
    voltage_default = next(d.register for d in SENSORS if d.key == "voltage")
    assert registers["voltage"] == voltage_default


async def test_reconfigure_success(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_config_flow_client: FakeModbusClient,
    mock_coordinator_client: FakeModbusClient,
) -> None:
    """Reconfigure moves the endpoint in place and reloads the entry."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**dict(ENTRY_DATA), CONF_HOST: "192.0.2.20"},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "192.0.2.20"
    assert config_entry.unique_id == "192.0.2.20:502:1"


async def test_reconfigure_cannot_connect(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_config_flow_client: FakeModbusClient,
) -> None:
    """A gateway that does not answer keeps the reconfigure form open."""
    config_entry.add_to_hass(hass)
    mock_config_flow_client.connect_result = False

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**dict(ENTRY_DATA), CONF_HOST: "192.0.2.20"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_reconfigure_already_configured(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
) -> None:
    """Reconfigure refuses to collide with another entry's endpoint."""
    config_entry.add_to_hass(hass)
    other = MockConfigEntry(
        domain=DOMAIN,
        data={**dict(ENTRY_DATA), CONF_HOST: "192.0.2.20"},
        options={},
        unique_id="192.0.2.20:502:1",
    )
    other.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**dict(ENTRY_DATA), CONF_HOST: "192.0.2.20"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
