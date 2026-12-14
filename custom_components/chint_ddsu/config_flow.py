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
    CONF_REGISTERS,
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


async def _test_connection(host: str, port: int) -> str | None:
    """Probe the gateway; return None on success or a short failure reason."""
    client = AsyncModbusTcpClient(host, port=port, timeout=_CONNECT_TIMEOUT)
    try:
        await client.connect()
        connected = client.connected
    except ModbusException as err:
        return str(err)
    finally:
        client.close()
    if connected:
        return None
    return "connection could not be established"


def _unique_id(user_input: dict[str, Any]) -> str:
    """Build the endpoint unique id from connection parameters."""
    return f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}:{user_input[CONF_SLAVE]}"


def _register_field(key: str) -> str:
    """Options-form field name for a sensor's register-address override."""
    return f"reg_{key}"


def _connection_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Build the connection form schema shared by user and reconfigure steps."""
    host_field = (
        vol.Required(CONF_HOST, default=defaults[CONF_HOST])
        if CONF_HOST in defaults
        else vol.Required(CONF_HOST)
    )
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)): str,
            host_field: str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): int,
            vol.Required(
                CONF_SLAVE,
                default=defaults.get(CONF_SLAVE, DEFAULT_SLAVE),
            ): int,
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): int,
        },
    )


class ChintDDSU666ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the UI setup and reconfigure flows."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle the initial connection step."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(_unique_id(user_input))
            self._abort_if_unique_id_configured()
            error = await _test_connection(user_input[CONF_HOST], user_input[CONF_PORT])
            if error is None:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                )
            errors["base"] = "cannot_connect"
            placeholders = {"error_detail": error}
        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input or {}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Change host/port/slave of an existing entry without deleting it."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            new_unique_id = _unique_id(user_input)
            if any(
                other.entry_id != entry.entry_id and other.unique_id == new_unique_id
                for other in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured")
            error = await _test_connection(user_input[CONF_HOST], user_input[CONF_PORT])
            if error is None:
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=new_unique_id,
                    data_updates=user_input,
                )
            errors["base"] = "cannot_connect"
            placeholders = {"error_detail": error}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema({**entry.data, **(user_input or {})}),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,  # ruff: ignore[unused-static-method-argument]
    ) -> ChintDDSU666OptionsFlow:
        """Return the options flow handler."""
        return ChintDDSU666OptionsFlow()


class ChintDDSU666OptionsFlow(OptionsFlow):
    """Handle options: scan interval, per-sensor deadbands, register overrides."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage the tunable options."""
        if user_input is not None:
            deadbands = {desc.key: user_input[desc.key] for desc in SENSORS}
            registers = {
                desc.key: int(user_input[_register_field(desc.key)]) for desc in SENSORS
            }
            return self.async_create_entry(
                title="",
                data={
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_DEADBANDS: deadbands,
                    CONF_REGISTERS: registers,
                },
            )

        options = self.config_entry.options
        current_deadbands: dict[str, float] = options.get(CONF_DEADBANDS, {})
        current_registers: dict[str, int] = options.get(CONF_REGISTERS, {})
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
        for desc in SENSORS:
            schema[
                vol.Required(
                    _register_field(desc.key),
                    default=current_registers.get(desc.key, desc.register),
                )
            ] = vol.Coerce(int)
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
