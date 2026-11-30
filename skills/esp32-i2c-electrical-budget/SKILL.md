---
name: esp32-i2c-electrical-budget
description: Use when an ESP32 I2C bus works with two devices and fails with six, when choosing pull-up resistors, or when a fast-mode bus shows clock stretching, NACKs or corrupted bytes after a cable change.
license: MIT
version: "1.1.0"
---

# I2C electrical budget: pull-up sizing and rise time

## Purpose

Size the pull-up resistors from the bus capacitance instead of habit. The
resistor has a window with two hard edges. The lower edge is sink current: a
device must pull SDA or SCL to 0.4 V while 3 mA flows (standard and fast
mode) or 20 mA (fast-mode plus), so Rp(min) = (VDD - 0.4) / I_sink. The upper
edge is rise time: UM10204 derives tr = 0.8473 x Rp x Cb from the 0.3 VDD to
0.7 VDD crossing, and caps tr at 1000 ns (standard), 300 ns (fast) or 120 ns
(fast-plus). "4.7k" sits inside the window only for a short, lightly loaded
bus.

The executable half of this skill is `tools/i2c_pullup.py`. Give it VDD, bus
capacitance and mode; it returns the window, an E24 suggestion, and exits
non-zero when the resistor you chose is outside the window.

## Required context

- Pull-up supply and whether it is the same rail as every device's VDD.
- Every device's SDA/SCL pin capacitance from its datasheet, plus trace and
  connector capacitance; the sum is Cb per line.
- Mode (standard 100 kHz, fast 400 kHz, fast-plus 1 MHz) and whether any
  device is only standard-mode rated.
- Cable length and whether the bus crosses a connector or an isolation barrier.

## Procedure

1. Sum Cb per line from the datasheets. If the figure is unknown, estimate
   10 pF per device and mark it as an estimate, not a measurement.
2. Compare Cb with the mode limit: 400 pF for standard and fast, 550 pF for
   fast-plus (UM10204 Table 10). Over the limit, no resistor fixes the bus;
   add a repeater or split the segment.
3. Compute Rp(min) = (VDD - 0.4) / I_sink for the mode's sink current.
4. Compute Rp(max) = tr_limit / (0.8473 x Cb) with tr_limit in the mode's ns.
5. If Rp(min) >= Rp(max) the window is empty: the bus is too capacitive for
   this mode. Drop to a slower mode or reduce Cb.
6. Pick an E24 value near the geometric middle of the window so tolerance
   and temperature keep both edges satisfied.
7. Run `python tools/i2c_pullup.py --vdd 3.3 --cb-pf 100 --mode fast --rp 2200`
   and treat a non-zero exit as a design change.
8. On hardware, scope SDA during the fastest transaction and measure the
   0.3 VDD to 0.7 VDD rise; compare with the limit, not with the calculation.

## Domain checklist

- Fast-mode plus lowers Rp(min) by allowing a 20 mA sink; that is a
  transceiver rating, not a licence: every device on the bus must be rated.
- The ESP32 datasheet describes its internal pull-ups only as "weak pull-up"
  and gives no ohm figure; they are far above Rp(max) for anything beyond a
  bench prototype and are not a bus design.
- A bus that passes at 25 C can fail hot: capacitance and leakage both rise
  with temperature, so leave 30 % of the rise-time budget unused.
- Different VDD rails on one bus need a level translator; a pull-up to the
  higher rail on a 3.3 V device violates its absolute maximum.
- ESP32 I2C pins are routed through the GPIO matrix, whose input path has a
  two-level synchronizer that is bypassed by default (C6 TRM 7.4.2); leave it
  enabled for an asynchronous bus and keep SCL within the controller's
  documented limit for the configured timing registers.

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
| Static | `tools/i2c_pullup.py` window and rise time with the real Cb | Cb is an estimate until the datasheets are summed |
| Host | UM10204 formula tests in `tests/test_hardware_checkers.py` | Does not model the device's own output stage |
| Build | Pinned SDK/toolchain build and artifact metadata | Does not prove board wiring or peripheral operation |
| Hardware | Scope SDA rise time at the fastest transaction, at min and max temperature | Applies only to the tested bus population |

## Deliverable

Return Cb with its source (datasheet or estimate), the Rp window, the chosen
E24 value, the computed rise time and the measured rise time. State what
remains unknown until measured: actual bus capacitance and the rise time at
the temperature and voltage extremes.

## References

- ESP-IDF programming guide: https://docs.espressif.com/projects/esp-idf/en/stable/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- NXP UM10204 Rev. 7.0, I2C-bus specification and user manual, section 7.1 Pull-up resistor sizing and Table 10: https://www.nxp.com/docs/en/user-guide/UM10204.pdf
