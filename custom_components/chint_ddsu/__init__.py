"""The Chint DDSU666 energy meter integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform

from .coordinator import DDSU666Coordinator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import DDSU666ConfigEntry

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: DDSU666ConfigEntry) -> bool:
    """Set up Chint DDSU666 from a config entry."""
    coordinator = DDSU666Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DDSU666ConfigEntry) -> bool:
    """Unload a config entry and close the Modbus connection."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok


async def _async_update_listener(
    hass: HomeAssistant,
    entry: DDSU666ConfigEntry,
) -> None:
    """Reload the entry when its options change (scan interval or deadbands)."""
    await hass.config_entries.async_reload(entry.entry_id)
