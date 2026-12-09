"""Pytest fixtures for the Chint DDSU666 integration tests."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.chint_ddsu.const import DOMAIN
from tests.common import ENTRY_DATA, TEST_UNIQUE_ID, FakeModbusClient

if TYPE_CHECKING:
    from collections.abc import Generator
    from typing import Any


@pytest.fixture(autouse=True)
def _auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Allow Home Assistant to load the custom integration in every test."""


@pytest.fixture
def fake_client() -> FakeModbusClient:
    """Return a single shared fake Modbus client."""
    return FakeModbusClient()


@pytest.fixture
def mock_coordinator_client(
    fake_client: FakeModbusClient,
) -> Generator[FakeModbusClient]:
    """Patch the coordinator's Modbus client with the shared fake."""
    with patch(
        "custom_components.chint_ddsu.coordinator.AsyncModbusTcpClient",
        return_value=fake_client,
    ):
        yield fake_client


@pytest.fixture
def mock_config_flow_client(
    fake_client: FakeModbusClient,
) -> Generator[FakeModbusClient]:
    """Patch the config flow's Modbus client with the shared fake."""
    with patch(
        "custom_components.chint_ddsu.config_flow.AsyncModbusTcpClient",
        return_value=fake_client,
    ):
        yield fake_client


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a mock config entry for the integration."""
    return MockConfigEntry(
        domain=DOMAIN,
        data=dict(ENTRY_DATA),
        options={},
        unique_id=TEST_UNIQUE_ID,
    )
