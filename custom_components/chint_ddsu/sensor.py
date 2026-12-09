"""Sensor platform for the Chint DDSU666 energy meter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import SensorEntity

from .entity import DDSU666Entity
from .registers import SENSORS

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .coordinator import DDSU666ConfigEntry, DDSU666Coordinator
    from .registers import DDSU666SensorEntityDescription


async def async_setup_entry(
    hass: HomeAssistant,  # ruff: ignore[unused-function-argument]
    entry: DDSU666ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the DDSU666 sensors from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        DDSU666Sensor(coordinator, description) for description in SENSORS
    )


class DDSU666Sensor(DDSU666Entity, SensorEntity):
    """A single register-backed DDSU666 sensor."""

    entity_description: DDSU666SensorEntityDescription

    def __init__(
        self,
        coordinator: DDSU666Coordinator,
        description: DDSU666SensorEntityDescription,
    ) -> None:
        """Initialise the sensor from its description."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.unique_id}_{description.key}"

    @property
    def native_value(self) -> float | None:
        """Held value for this sensor, or None when unavailable."""
        return self.coordinator.data.get(self.entity_description.key)
