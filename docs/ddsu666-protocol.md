# DDSU666 technical parameters and Modbus protocol reference

This document collects the technical parameters and the RS485 / Modbus-RTU
protocol of the Chint DDSU666 single-phase DIN-rail energy meter, mainly as a
**reference for future protocol development**. The register map matches
[`registers.py`](../custom_components/chint_ddsu/registers.py) and has been
validated against a real meter.

[简体中文](ddsu666-protocol.zh-Hans.md)

## Scope

- Applies to the Chint **DDSU666** single-phase electronic energy meter
  (DIN-rail mount).
- The specific unit this integration's author uses (per the Taobao listing):
  **DDSU666 5(80)A multifunction meter with RS485 communication and backlight,
  Modbus-RTU preferred** (informally the "Kunlun" edition), bought on Taobao,
  2021-06-21.
- Appearance and silkscreen vary between batches/variants, but as long as the
  unit speaks RS485 + Modbus-RTU the register map matches this document.

## Technical parameters

Typical DDSU666 single-phase ratings (the manufacturer's manual is authoritative):

| Parameter            | Value                                                   |
| -------------------- | ------------------------------------------------------- |
| Model                | DDSU666 single-phase electronic energy meter (DIN-rail) |
| Accuracy class       | Active energy class 1 (Class 1)                         |
| Reference voltage Un | 220 V (single-phase AC)                                 |
| Reference frequency  | 50 Hz (operating range ~45–65 Hz)                       |
| Basic/max current    | 5(80) A (basic current 5 A, maximum 80 A)               |
| Communication        | RS485 (half duplex)                                     |
| Protocol             | Modbus-RTU and DL/T 645-2007 (switchable)               |
| Mounting             | Standard DIN 35 mm rail, modular form factor            |
| Display              | Backlit LCD (the author's variant is backlit)           |

> Accuracy, reference voltage/frequency, etc. are per the meter nameplate and
> manufacturer manual; the table above lists common DDSU666 single-phase ratings.

## Communication parameters

- **Default DL/T 645-2007 mode**: 8 data bits, no parity, 2 stop bits (8N2),
  2400 bps.
- **Switch to Modbus-RTU**: write `2` to register `0x0005` (ChangeProtocol), or
  send the DL/T645 switch frame per the manufacturer manual. On success the meter
  screen changes from `DLT645` to `Modbus`, and the number shown afterwards is the
  Modbus slave address in decimal.
- **Modbus-RTU default**: 9600 bps, 8N1.
- **Baud-rate register** `0x000C` (BAud): `0`=1200, `1`=2400, `2`=4800, `3`=9600 bps.
- **Slave-address register** `0x0006` (Addr), valid only in Modbus-RTU mode; up to
  32 meters per bus.
- Function codes: `03H` read holding registers (used by this integration); `06H` /
  `10H` write registers (configuration only; this integration never writes).
- Behind an RS485-to-Modbus-TCP gateway the integration reaches the meter over
  **Modbus TCP**; the function codes and register addresses are unchanged.

## Data format

- Every **measurement** is a 32-bit IEEE-754 float (float32) spanning **two
  consecutive holding registers**.
- Byte order: **big-endian, high word first** (register `N` = high 16 bits, `N+1`
  = low 16 bits). This matches the Home Assistant built-in modbus default and the
  values the meter reports today.
- Reference decode: `struct.unpack(">f", struct.pack(">HH", high, low))`.
- **Configuration registers** are 16-bit integers (int, one register each).

## Register map

### Configuration / setting registers (int, 1 word)

| Address  | Code           | Description                                     | R/W |
| -------- | -------------- | ----------------------------------------------- | --- |
| `0x0000` | UcodE          | Programming password                            | R   |
| `0x0001` | REV            | Software / firmware version                     | R/W |
| `0x0002` | CLrE           | Energy clear (write `1` to clear total energy)  | R/W |
| `0x0005` | ChangeProtocol | Protocol switch (`2`=Modbus-RTU, `1`=DL/T645)   | R/W |
| `0x0006` | Addr           | Modbus slave address (Modbus mode only)         | R/W |
| `0x000C` | BAud           | Baud rate (`0`=1200/`1`=2400/`2`=4800/`3`=9600) | R/W |

> `0x0003`–`0x0004`, `0x0007`–`0x000B`, `0x000D`–`0x0010` are marked RESERVED in
> the public protocol table.

### Measurement registers (float32, 2 words, big-endian high word first, FC `03H`)

| Address  | Code     | Description                  | Unit                |
| -------- | -------- | ---------------------------- | ------------------- |
| `0x2000` | U        | A-phase voltage              | V                   |
| `0x2002` | I        | A-phase current              | A                   |
| `0x2004` | P        | Instantaneous active power   | kW                  |
| `0x2006` | Q        | Instantaneous reactive power | kW (physically var) |
| `0x2008` | S        | Instantaneous apparent power | kW (physically VA)  |
| `0x200A` | PF       | Total power factor           | —                   |
| `0x200C` | RESERVED | Reserved                     | —                   |
| `0x200E` | Freq     | Grid frequency               | Hz                  |
| `0x2010` | RESERVED | Reserved                     | —                   |

### Energy registers (float32, 2 words)

| Address  | Code | Description                                                    | Unit |
| -------- | ---- | -------------------------------------------------------------- | ---- |
| `0x4000` | Ep   | Total active energy (forward / consumed)                       | kWh  |
| `0x400A` | —    | Reverse / exported active energy (bidirectional or -H variant) | kWh  |

- The public single-phase DDSU666 protocol table lists only `0x4000` (Ep).
  `0x400A` (reverse energy) appears on bidirectional-metering or DDSU666-H
  variants; this integration reads it **best effort**, so an import-only meter
  simply reports that sensor unavailable and the rest are unaffected.

## Identity / model registers

- `0x0001` (REV): software version. The integration reads it and shows it as the
  device **firmware version (`sw_version`)**.
- `0x000B`: marked RESERVED in the public table. Some masters (for example Huawei
  inverters) read this reserved region as a **meter identification / model** word.
  The integration reads `0x000B` best effort as a meter-type hint; a failed read
  or an all-ones value (`0xFFFF`) is ignored.
- In Home Assistant the device model is fixed as **DDSU666** and the manufacturer
  as **Chint** (see the `DeviceInfo` in
  [`entity.py`](../custom_components/chint_ddsu/entity.py)).

## Mapping to this integration (for future development)

- The register map's single source of truth is the `SENSORS` table in
  [`registers.py`](../custom_components/chint_ddsu/registers.py); adding a
  measurement is one row (address, unit, device class, deadband, precision) with
  no platform-code change.
- Reading and decoding live in
  [`coordinator.py`](../custom_components/chint_ddsu/coordinator.py):
  - The measurement block is read in one contiguous request from `0x2000`;
    forward energy (`0x4000`) and reverse energy (`0x400A`) are each read
    separately.
  - `_decode_float()` decodes float32 big-endian, high word first.
  - The identity registers are read once on the first poll (13 registers from
    `0x0000`; firmware offset 1, meter-type offset 11).
  - pymodbus 3.10 renamed the `unit`/`slave` keyword to `device_id`; the
    coordinator probes which keyword the installed version accepts.

## References

- Protocol and register table (English): <https://www.modbus.cn/en/10181.html>
- Chint official product page: <https://www.chintglobal.com/global/en/products/instruments-meters/electricity-meter/ddsu666.html>
- DDSU666 manual (English PDF): <https://www.klinkmann.com/hubfs/e-Catalogue/Chint/DDSU666%20manual%20(Eng).pdf>
- Third-party register cross-reference: <https://www.aggsoft.com/modbus-data-logging/chint-instrument.htm>

> The links above are manufacturer / neutral technical references for protocol
> development only; the authoritative values are your meter's nameplate and the
> manufacturer manual.
