"""Diagnostics support for the Chint DDSU666 integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import DDSU666ConfigEntry

TO_REDACT = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # ruff: ignore[unused-function-argument]
    entry: DDSU666ConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostics for a config entry."""
    coordinator = entry.runtime_data
    update_interval = coordinator.update_interval
    last_exception = coordinator.last_exception
    return {
        "entry_data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "unique_id": entry.unique_id,
        "data": coordinator.data,
        "device": {
            "firmware_version": coordinator.firmware_version,
            "meter_type": coordinator.meter_type,
            "export_supported": coordinator.export_supported,
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": (
                str(last_exception) if last_exception is not None else None
            ),
            "update_interval_seconds": (
                update_interval.total_seconds() if update_interval else None
            ),
            "id_kwarg": coordinator.id_kwarg,
        },
    }
