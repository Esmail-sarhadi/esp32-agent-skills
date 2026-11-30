---
name: esp32-rs485-termination-bias
description: Use when an ESP32 RS-485 bus reads 0xFF, framing errors or phantom Modbus addresses while every driver is tri-stated, or when choosing bias and termination resistors for a multi-node bus.
license: MIT
version: "1.1.0"
---

# RS-485 fail-safe bias and termination

## Purpose

Decide, before the first node is built, whether an RS-485 bus has a defined
idle state. A receiver outputs a valid bit only while the differential voltage
across A/B is outside +/-200 mV (TI SLLA070D, section 2.2). With every driver
tri-stated the two wires float, the receiver lands in its transition region,
and the UART sees framing errors or bytes that look like a slave address.
Fail-safe bias resistors hold the idle bus above +200 mV; the two termination
resistors keep that voltage defined instead of letting it ring.

The executable half of this skill is `tools/rs485_bias.py`. Run it with the
resistors and node count; it exits non-zero when the idle bus is under 200 mV
or the bus carries more than 32 unit loads.

## Required context

- Transceiver part numbers and their input load: 1, 1/2, 1/4 or 1/8 unit load.
- Bias supply (3.3 V or 5 V) and both bias resistor values.
- Node count, cable length, and whether both ends carry a 120 ohm resistor.
- Whether any node relies on an internal fail-safe receiver instead of bias.

## Procedure

1. Count unit loads: nodes x unit-load fraction. Above 32 the bus is out of
   specification regardless of bias (SLLA070D, TIA/EIA-485-A limit).
2. Model the bus as the two 120 ohm terminators in parallel (60 ohm) with
   every transceiver's input resistance (12 kOhm per unit load) in parallel.
3. Compute the idle voltage: V = VCC x R_parallel / (R_pull-up + R_parallel +
   R_pull-down). Require at least 200 mV plus margin for tolerance.
4. Check the bias current: VCC / (R_pull-up + R_pull-down + R_parallel) must
   stay within what a low-power node can afford continuously.
5. Confirm termination exists at exactly two physical ends. A third resistor
   loads every driver below its 60 ohm drive capability.
6. Confirm common-mode range: the bias must keep A/B inside -7 V to +12 V at
   every node, including nodes on a different earth reference.
7. Run `python tools/rs485_bias.py --vcc 3.3 --pull-up 560 --pull-down 560 --nodes 32`
   and treat a non-zero exit as a design change, not a warning.
8. On hardware, scope A-B with every driver disabled and verify a stable
   +200 mV or more; then verify a driven 0 still reaches below 200 mV.

## Domain checklist

- The popular 560 ohm / 3.3 V pair holds only 146 mV on a 32-unit-load bus:
   it fails the threshold, and only passes with a lightly loaded bus.
- Reducing unit loads (1/8 UL transceivers) lowers the load and lets the same
   bias resistors reach the threshold on large buses.
- Internal fail-safe receivers guarantee a known idle output but do not
   define the bus voltage; they do not replace bias on a long bus.
- Isolated transceivers need bias on the isolated side; a bias on the
   non-isolated side does nothing for the bus segment.
- Stub lengths off the main pair must stay short; the bus is a transmission
  line and the termination only matches the main run.

## Safety and security

- Never invent GPIO capabilities, voltage tolerance, radio limits, memory capacity or peripheral availability.
- Never disable brownout detection, watchdogs, TLS verification or security controls to hide a defect.
- Never treat an ESP32 as a safety-rated controller or replacement for independent protective hardware.
- Keep credentials, private keys and sensitive device telemetry out of source, logs and examples.
- Treat eFuse, secure-boot, flash-encryption and production provisioning as irreversible/human-approved operations.
- A successful build does not prove electrical, RF, EMC, thermal or field reliability.

## Validation matrix

| Level | Evidence | Limitation |
|---|---|---|
| Static | `tools/rs485_bias.py` output with the real resistor values | Uses typical transceiver figures, not the specific part |
| Host | Deterministic Thevenin model in `tests/test_hardware_checkers.py` | Does not model cable, stubs or common-mode drift |
| Build | Pinned SDK/toolchain build and artifact metadata | Does not prove board wiring or peripheral operation |
| Hardware | Scope A-B with all drivers disabled; verify >= 200 mV idle and a clean driven 0 | Applies only to tested bus length and node count |

## Deliverable

Return the idle-bus voltage with margin, the unit-load total, the termination
map (which two ends), the bias current cost, and the scope capture from
hardware. State what remains unknown: the transceiver's actual input
resistance and the common-mode voltage at each node until measured.

## References

- ESP-IDF programming guide: https://docs.espressif.com/projects/esp-idf/en/stable/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- TI SLLA070D, RS-422 and RS-485 Standards Overview (200 mV threshold, 32 unit loads, 12 kOhm per UL): https://www.ti.com/lit/an/slla070d/slla070d.pdf
