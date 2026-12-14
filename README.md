# Chint DDSU666 Energy Meter for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/wuwentao/chint-ddsu/actions/workflows/validate.yml/badge.svg)](https://github.com/wuwentao/chint-ddsu/actions/workflows/validate.yml)
[![Tests](https://github.com/wuwentao/chint-ddsu/actions/workflows/tests.yml/badge.svg)](https://github.com/wuwentao/chint-ddsu/actions/workflows/tests.yml)

A Home Assistant custom integration (installable through HACS) for the **Chint
DDSU666** single-phase DIN-rail energy meter, read over Modbus TCP through an
RS485-to-Modbus-TCP gateway.

[简体中文](README.zh-Hans.md)

## Why this exists

Home Assistant's built-in `modbus:` platform writes a new recorder row on almost
every poll, because the meter's electrical readings wiggle continuously and the
built-in platform has no change threshold. With a 15 s scan that is thousands of
rows per sensor per day, and the four noisiest sensors on one such meter produced
roughly 200,000 rows — about 15 % of a 1.3-million-row database.

This integration replaces the YAML `modbus:` block and adds the one thing the
built-in platform cannot do: a **per-sensor deadband**. A reading is only recorded
when it moves by at least its configured threshold; smaller movements hold the
previous value, so Home Assistant fires no state change and the recorder writes no
row. Every sensor also carries a `state_class`, so Home Assistant keeps long-term
statistics (min / mean / max, or an increasing total for energy) regardless of how
aggressively raw states are later purged.

A history-preserving [migration runbook](docs/migration.md) is included so you can
switch from the YAML configuration to this integration **without losing any of
your existing history**.

## Features

- Local polling over Modbus TCP, no cloud dependency (`iot_class: local_polling`).
- UI configuration (config flow) — no YAML required.
- Nine sensors grouped under one device, including imported and exported energy.
- Per-sensor deadband and scan interval, tunable from the options dialog.
- Per-sensor Modbus register-address overrides for meter variants that place a
  value at a non-default register.
- Reconfigure the gateway host, port, or slave id in place, without deleting the
  device or losing history.
- Long-term statistics on every sensor.
- Device firmware version and meter type read from the identity registers and
  shown on the device page.
- Diagnostics download with the gateway host redacted.
- English and Simplified Chinese translations.

## Requirements

- Home Assistant **2024.12.0** or newer.
- A Chint DDSU666 meter reachable over Modbus TCP (a native TCP meter, or an
  RS485 meter behind an RS485-to-Modbus-TCP gateway).
- The gateway host/IP, TCP port (default `502`), and the meter's Modbus slave id
  (default `1`).

## Installation

### HACS (recommended)

1. In HACS, open the three-dot menu → **Custom repositories**.
2. Add `https://github.com/wuwentao/chint-ddsu` with category **Integration**.
3. Search for **Chint DDSU666 Energy Meter**, install it, and restart Home
   Assistant.

### Manual

Copy `custom_components/chint_ddsu/` into your Home Assistant `config/custom_components/`
directory and restart.

## Configuration

Add the integration from **Settings → Devices & services → Add integration →
Chint DDSU666 Energy Meter** and fill in:

| Field           | Meaning                                                        | Default   |
| --------------- | -------------------------------------------------------------- | --------- |
| Device name     | Name shown for the device and used in entity ids               | `DDSU666` |
| Gateway host    | Hostname or IP of the Modbus-TCP gateway (e.g. `<GATEWAY_IP>`) | —         |
| Gateway port    | Modbus TCP port                                                | `502`     |
| Modbus slave id | The meter's unit/slave address                                 | `1`       |
| Scan interval   | Seconds between polls                                          | `15`      |

The connection is validated before the entry is created. The entry is uniquely
identified by `host:port:slave`, so the same meter cannot be added twice.

### Reconfigure (change host, port, or slave)

If the gateway's IP, port, or the meter's slave id changes, use the device's
**Reconfigure** action instead of deleting and re-adding it. The endpoint is
updated in place and the entry reloads, so every entity keeps its history. The
new endpoint is validated first and is rejected if it collides with another
configured meter.

### Options (deadband, scan interval, register addresses)

Open the integration's **Configure** dialog to change the scan interval, each
sensor's deadband, and — for non-standard meter variants — each sensor's Modbus
register address. A reading is recorded only when it moves by at least its
deadband; the held value is rounded to the sensor's precision before it is
published. Leave the register fields at their defaults unless your meter maps a
value to a different register. Changing an option reloads the entry.

## Entities

One device (**Chint / DDSU666**) exposes nine sensors. The register map is the
single source of truth in [`registers.py`](custom_components/chint_ddsu/registers.py).

| Sensor          | Register | Unit | Device class | State class      | Precision | Default deadband |
| --------------- | -------- | ---- | ------------ | ---------------- | --------- | ---------------- |
| Voltage         | `0x2000` | V    | voltage      | measurement      | 1         | 0.5              |
| Current         | `0x2002` | A    | current      | measurement      | 2         | 0.02             |
| Active power    | `0x2004` | kW¹  | power        | measurement      | 3         | 0.005            |
| Reactive power  | `0x2006` | kW¹  | power        | measurement      | 3         | 0.005            |
| Apparent power  | `0x2008` | kW¹  | power        | measurement      | 3         | 0.005            |
| Power factor    | `0x200A` | —    | power_factor | measurement      | 2         | 0.01             |
| Frequency       | `0x200E` | Hz   | frequency    | measurement      | 2         | 0.02             |
| Total energy    | `0x4000` | kWh  | energy       | total_increasing | 2         | 0.01             |
| Exported energy | `0x400A` | kWh  | energy       | total_increasing | 2         | 0.01             |

All values are IEEE-754 float32 stored in two consecutive holding registers,
big-endian with the high word first (register `N` = high word, `N+1` = low word),
matching the Home Assistant modbus default and the values the meter reports today.

The imported-energy (`0x4000`) and exported-energy (`0x400A`) sensors are each
read separately from the instantaneous block, so a batched read never spans an
unused register gap. The exported-energy read is **best effort**: on a meter
variant that does not implement `0x400A`, that sensor reports unavailable and the
other eight are unaffected.

¹ **Active, reactive and apparent power all use the `kW` unit and `power` device
class.** The meter reports P/Q/S natively in kW (consecutive float32 registers
sharing one unit). The original YAML mislabeled active power as `W` with a coarse
`5.0`/precision-0 deadband, so any sub-kW load rounded to 0 and never updated;
this integration corrects it to `kW`. The stored numeric values are unchanged, so
recorder history stays on one continuous series — only the unit label changes.
The physically correct units for reactive/apparent are `var` and `VA`; switching
them is an optional follow-up that would start a fresh statistics series (see the
note in `registers.py`).

## Hardware and protocol reference

The meter is a Chint **DDSU666** single-phase DIN-rail energy meter that speaks
RS485 Modbus-RTU (function code `03H`), reached over Modbus TCP through an
RS485-to-Modbus-TCP gateway. All measurements are float32 across two holding
registers, big-endian with the high word first.

The full register map, communication parameters (baud rate, DL/T645 → Modbus
switch, slave address), identity registers, and links to the manufacturer manuals
are in **[docs/ddsu666-protocol.md](docs/ddsu666-protocol.md)**
([简体中文](docs/ddsu666-protocol.zh-Hans.md)). It is kept in sync with
[`registers.py`](custom_components/chint_ddsu/registers.py) as a reference for
future protocol development. The official product page is
[chintglobal.com](https://www.chintglobal.com/global/en/products/instruments-meters/electricity-meter/ddsu666.html).

![Chint DDSU666 single-phase DIN-rail energy meter](docs/images/ddsu666.png)

_Standard Chint DDSU666 (the author's unit is the backlit RS485 "Kunlun" variant, so appearance may differ). Image: Chint._

Integration branding — using the Chint logo as the integration icon/logo while
keeping the device model as DDSU666 — is documented in
**[docs/branding.md](docs/branding.md)** ([简体中文](docs/branding.zh-Hans.md)).

## Migration from the built-in `modbus:` platform

Switching from YAML `modbus:` to this integration can keep **all** of your
existing history. The recorder stores history against the entity-id _string_, so
if the new entities record under your old entity ids the rows reattach with no
data copied. The full, backup-gated, read-only-verified procedure — plus how to
reclaim the space the old churn already consumed — is in
**[docs/migration.md](docs/migration.md)** ([简体中文](docs/migration.zh-Hans.md)).

## Development

The environment is managed with [uv](https://docs.astral.sh/uv/). Python 3.14+.

```bash
uv sync --locked                                   # dev tools
uv run --no-sync pre-commit run --all-files        # ruff, format, codespell, ...
uv sync --locked --no-default-groups --group test  # HA test harness
uv run --no-sync pytest \
  --cov=custom_components.chint_ddsu --cov-report=term-missing
```

Tests must keep 100 % coverage. Commits follow
[Conventional Commits](https://www.conventionalcommits.org/).

## License

[MIT](LICENSE).
