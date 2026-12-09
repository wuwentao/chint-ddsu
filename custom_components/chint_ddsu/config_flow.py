"""Config and options flow for the Chint DDSU666 integration."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

from .const import (
    CONF_DEADBANDS,
    CONF_SLAVE,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE,
    DOMAIN,
)
from .registers import SENSORS

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_CONNECT_TIMEOUT = 5


async def _test_connection(host: str, port: int) -> bool:
    """Return True if a Modbus TCP connection to the gateway can be opened."""
    client = AsyncModbusTcpClient(host, port=port, timeout=_CONNECT_TIMEOUT)
    try:
        await client.connect()
        connected = client.connected
    except ModbusException:
        return False
    finally:
        client.close()
    return connected


class ChintDDSU666ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the UI setup flow."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle the initial connection step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            unique_id = (
                f"{user_input[CONF_HOST]}:"
                f"{user_input[CONF_PORT]}:{user_input[CONF_SLAVE]}"
            )
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            if await _test_connection(user_input[CONF_HOST], user_input[CONF_PORT]):
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                )
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                    vol.Required(CONF_SLAVE, default=DEFAULT_SLAVE): int,
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=DEFAULT_SCAN_INTERVAL,
                    ): int,
                },
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,  # ruff: ignore[unused-static-method-argument]
    ) -> ChintDDSU666OptionsFlow:
        """Return the options flow handler."""
        return ChintDDSU666OptionsFlow()


class ChintDDSU666OptionsFlow(OptionsFlow):
    """Handle the options flow: scan interval plus per-sensor deadbands."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage the tunable options."""
        if user_input is not None:
            deadbands = {desc.key: user_input[desc.key] for desc in SENSORS}
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_DEADBANDS: deadbands,
                },
            )

        options = self.config_entry.options
        current_deadbands: dict[str, float] = options.get(CONF_DEADBANDS, {})
        current_scan = options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        schema: dict[Any, Any] = {
            vol.Required(CONF_SCAN_INTERVAL, default=current_scan): int,
        }
        for desc in SENSORS:
            schema[
                vol.Required(
                    desc.key,
                    default=current_deadbands.get(desc.key, desc.deadband),
                )
            ] = vol.Coerce(float)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
