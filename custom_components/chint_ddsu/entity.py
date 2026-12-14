"""Base entity for the Chint DDSU666 integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import DDSU666Coordinator


class DDSU666Entity(CoordinatorEntity[DDSU666Coordinator]):
    """Common base that binds every entity to the coordinator and one device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DDSU666Coordinator) -> None:
        """Initialise the shared device info."""
        super().__init__(coordinator)
        # sw_version comes from the identity register read at first poll; it is
        # None on meters that do not expose it, which DeviceInfo then omits.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.unique_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=coordinator.device_name,
            sw_version=coordinator.firmware_version,
        )
