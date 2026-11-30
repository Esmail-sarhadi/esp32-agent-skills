---
name: esp32-rtc-drift-calibration
description: Use when an ESP32 deep-sleep node wakes at the wrong minute, its timestamps drift without NTP, or when deciding between the internal RC slow clock, a 32.768 kHz crystal and calibration for a timekeeping budget.
license: MIT
version: "1.1.0"
---

# RTC slow clock: drift budget and calibration

## Purpose

Turn the slow-clock source and the sleep period into a drift number before
the BOM is fixed. The ESP32-C6 keeps time in deep sleep on RTC_SLOW_CLK,
which can be the internal 136 kHz RC oscillator, a 32.768 kHz crystal, or an
external clock on XTAL_32K_P (C6 datasheet v1.6, section 4.1.3.3). The RC
oscillator's tolerance is process and temperature dependent and Espressif
does not publish a single figure for it; the crystal is specified in ppm on
its own datasheet. The two sources differ by orders of magnitude, and "add a
crystal" is the wrong fix when the real problem is an uncalibrated RC.

The executable half of this skill is `tools/rtc_slow_clock.py`. Give it the
source and the sleep period; it exits non-zero when an uncalibrated RC is
asked to keep time across sleep.

## Required context

- The configured RTC slow-clock source and whether calibration runs before
  sleep (`RTC_SLOW_CLK` and the calibration setting in sdkconfig).
- The sleep period and the acceptable time error per wake and per day.
- For a crystal: its ppm rating and the load capacitors CL1/CL2 fitted.
- Whether the node can resync with NTP, GPS or a host, and how often.

## Procedure

1. Identify the slow-clock source from sdkconfig and the actual board; the
   default on most modules is the internal RC, not a crystal.
2. Measure the drift instead of assuming it: wake every N minutes, compare
   with a reference, and record the error per wake. Pass it to the checker
   as `--ppm`.
3. Compute error per sleep: seconds x ppm / 1e6. Compute drift per day:
   86_400 s x ppm / 1e6.
4. If the source is RC and calibration is off, that is a design error for
   any timekeeping use; enable calibration or change the source.
5. If calibration is on, the residual drift is dominated by temperature, not
   the initial tolerance; a daily resync still has to be part of the design.
6. If the source is a crystal over 50 ppm, check the load capacitors against
   the crystal datasheet before blaming the part; a wrong CL shifts ppm.
7. Run `python tools/rtc_slow_clock.py --source rc --sleep-min 10` and treat
   a non-zero exit as a design change.
8. On hardware, log wake timestamps against a reference over at least one
   full temperature cycle; drift at 25 C is not the worst case.

## Domain checklist

- The internal RC slow clock is listed at 136 kHz for the C6; the datasheet
  gives no tolerance number for it, so a 5 % working value is conservative,
  not a specification.
- A 32.768 kHz crystal moves the problem from percent to ppm; the crystal's
  own ppm then dominates, and the load capacitors decide whether it hits it.
- GPIO0/GPIO1 on the H2 are XTAL_32K_P/XTAL_32K_N when an external crystal is
  fitted; those pins are then not GPIO.
- Calibration measures the RC against the fast clock; it costs a short awake
  window before each sleep and does not track temperature afterwards.
- A drift-free clock is not a correct clock: without an absolute reference
  the time is still wrong, only consistently so.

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
| Static | `tools/rtc_slow_clock.py` drift per sleep and per day for the chosen source | Uses working values, not the measured part |
| Host | Drift arithmetic tests in `tests/test_hardware_checkers.py` | Does not model temperature or ageing |
| Build | Pinned SDK/toolchain build and artifact metadata | Does not prove board wiring or peripheral operation |
| Hardware | Wake-timestamp log against a reference across a temperature cycle | Applies only to the tested board and crystal |

## Deliverable

Return the slow-clock source, the measured or assumed ppm with its origin,
the error per wake and per day, the resync interval, and the hardware log.
State what remains unknown until measured: the actual ppm of the part on the
board across the product's temperature range.

## References

- ESP-IDF programming guide: https://docs.espressif.com/projects/esp-idf/en/stable/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- ESP32-C6 Series Datasheet v1.6, section 4.1.3.3 Clock (136 kHz internal slow RC, 32 kHz external crystal): https://documentation.espressif.com/esp32-c6_datasheet_en.pdf
