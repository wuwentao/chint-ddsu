"""Register map and sensor entity descriptions for the Chint DDSU666.

This table is the single source of truth that drives the whole integration: the
coordinator reads the listed holding registers, and ``sensor.py`` turns each row
into a ``SensorEntity``. Add or change a measurement here; the platform code does
not need to change.

All measurements are 32-bit IEEE-754 floats stored in two consecutive holding
registers, big-endian with the high word first (register N = high word, N+1 =
low word), which matches the Home Assistant modbus default and the values the
meter reports today.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
)

# Read groups decide how the coordinator fetches each sensor (see coordinator.py):
#   - MEASUREMENT sensors share one contiguous holding-register block.
#   - ENERGY is the imported-energy total; its own small read, required.
#   - EXPORT is the exported-energy total; a separate best-effort read, because a
#     meter variant that does not implement that register must not fail the poll.
GROUP_MEASUREMENT: Final = "measurement"
GROUP_ENERGY: Final = "energy"
GROUP_EXPORT: Final = "export"


@dataclass(frozen=True, kw_only=True)
class DDSU666SensorEntityDescription(SensorEntityDescription):
    """Describe one DDSU666 register-backed sensor.

    ``register`` is the first (high-word) holding-register address; every value
    occupies that register and the next one. ``group`` selects the read strategy
    (see the group constants above). ``deadband`` is the smallest change, in
    native units, that is allowed to produce a new recorded value: readings that
    move less than this hold the previous value, so Home Assistant fires no state
    change and the recorder writes no row. ``precision`` is the number of decimals
    the held value is rounded to before it is published.
    """

    register: int
    deadband: float
    precision: int
    group: str = GROUP_MEASUREMENT


# Block 1: instantaneous electrical quantities, 0x2000..0x200F (0x200C/0x200D unused).
# Block 2: cumulative energy registers. 0x4000 = imported (consumed) active
# energy; 0x400A = exported active energy (populated only on meters wired for
# bidirectional metering), read best-effort so an import-only meter is unaffected.
SENSORS: tuple[DDSU666SensorEntityDescription, ...] = (
    DDSU666SensorEntityDescription(
        key="voltage",
        translation_key="voltage",
        register=0x2000,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        precision=1,
        deadband=0.5,
    ),
    DDSU666SensorEntityDescription(
        key="current",
        translation_key="current",
        register=0x2002,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        precision=2,
        deadband=0.02,
    ),
    # Active, reactive and apparent power are all reported natively in kW: they
    # are consecutive float32 registers that share one unit. The original YAML
    # mislabeled active power as ``W`` and left precision 0 with a 5.0 deadband,
    # so a real sub-kW load rounded to 0 and never updated; it is corrected to kW
    # here. The stored numeric values are unchanged (a ~0.27 kW reading stays
    # ~0.27), so recorder history stays on one continuous series and only the
    # unit label changes. The physically correct units for reactive/apparent are
    # var / VA; switching is an optional follow-up documented in the README (it
    # would start a fresh statistics series).
    DDSU666SensorEntityDescription(
        key="active_power",
        translation_key="active_power",
        register=0x2004,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        precision=3,
        deadband=0.005,
    ),
    DDSU666SensorEntityDescription(
        key="reactive_power",
        translation_key="reactive_power",
        register=0x2006,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        precision=3,
        deadband=0.005,
    ),
    DDSU666SensorEntityDescription(
        key="apparent_power",
        translation_key="apparent_power",
        register=0x2008,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        precision=3,
        deadband=0.005,
    ),
    DDSU666SensorEntityDescription(
        key="power_factor",
        translation_key="power_factor",
        register=0x200A,
        device_class=SensorDeviceClass.POWER_FACTOR,
        native_unit_of_measurement=None,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        precision=2,
        deadband=0.01,
    ),
    DDSU666SensorEntityDescription(
        key="frequency",
        translation_key="frequency",
        register=0x200E,
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        precision=2,
        deadband=0.02,
    ),
    DDSU666SensorEntityDescription(
        key="total_energy",
        translation_key="total_energy",
        register=0x4000,
        group=GROUP_ENERGY,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        precision=2,
        deadband=0.01,
    ),
    # Exported (fed-back) active energy at 0x400A. Read best-effort: on a meter
    # that does not implement the register the sensor simply stays unavailable,
    # while total_energy (0x4000) is unaffected. The sign is preserved (not
    # abs()), so a reverse-metering install reports the true exported total.
    DDSU666SensorEntityDescription(
        key="export_energy",
        translation_key="export_energy",
        register=0x400A,
        group=GROUP_EXPORT,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        precision=2,
        deadband=0.01,
    ),
)
