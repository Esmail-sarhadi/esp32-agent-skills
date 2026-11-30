---
name: esp32-industrial-watchdog-policy
description: Use when an ESP32 device reboots in a loop during a legitimate flash write, OTA verify or TLS handshake, or when sizing watchdog stage timeouts and feed points for an industrial product that must not reset mid-task.
license: MIT
version: "1.1.0"
---

# Industrial watchdog policy: stage budgets and feed points

## Purpose

Make every watchdog stage longer than the longest call it guards, and put the
feed where the work actually completes. A watchdog that fires during a
legitimate blocking call does not make the product safer; it turns a slow
flash write into a reboot loop in the field. The C6 has three digital
watchdogs: one MWDT in each timer group and one RWDT in the RTC module, each
with four stages and a per-stage action (TRM v1.2, chapter 15), plus the
analog Super Watchdog that resets the chip in slightly under one second.

The executable half of this skill is `tools/wdt_budget.py`. Give it the
clock, prescaler and stage tick counts plus the longest guarded call; it
exits non-zero when any stage is shorter than that call.

## Required context

- Which watchdog guards the task: MWDT0, MWDT1 or RWDT, and its clock source.
- The prescaler (MWDT only; RWDT counts RTC_SLOW_CLK directly) and the four
  stage hold values, in the chip's register units.
- The longest single blocking call under that watchdog: flash erase, OTA
  image verify, TLS handshake, sensor warm-up.
- The RTC slow-clock source: the internal 136 kHz RC or a 32.768 kHz crystal.

## Procedure

1. Convert every stage to milliseconds: ticks x prescaler / clock_hz. For
   RWDT use RTC_SLOW_CLK as the clock and a prescaler of 1.
2. Compare each stage with the longest guarded call. Any stage at or below
   that call is a design error, not a tuning knob.
3. Keep at least 50 % headroom over the longest call; flash erase time grows
   with wear and temperature.
4. Order the actions: stage 0 interrupt, later stages CPU reset, core reset,
   then system reset (RWDT only), so an interrupt handler gets a chance to
   log before a reset.
5. Unlock the registers with the write key 0x50D83AA1 before any config
   write and relock afterwards; an unlocked watchdog can be disabled by a
   stray write (TRM 15.2.2.3).
6. Account for the slow-clock source: a hold value tuned on the 136 kHz RC
   lasts about 4.2x longer on a 32.768 kHz crystal. Re-verify after any clock
   change.
7. Run `python tools/wdt_budget.py --wdt mwdt --clock-mhz 80 --stages 80000000 --longest-ms 900`
   for each watchdog and treat a non-zero exit as a design change.
8. On hardware, log the reset reason and the stage that fired; a watchdog
   reset in the field without that record is a mystery, not a diagnosis.

## Domain checklist

- During flash boot, MWDT0 and RWDT are enabled automatically with a reset
  action at stage 0; clear the flash-boot bits before configuring your own.
- The RWDT stage-0 hold is shifted by EFUSE_WDT_DELAY_SEL + 1, and the fuse
  reset value is 0, so the effective reset hold is 400_000 slow-clock cycles.
- The Super Watchdog fires in slightly under one second regardless of RWDT;
  four short RWDT stages that sum under one second never get to act.
- Do not disable the watchdog to make a slow call survive; split the call or
  feed from the point where progress is proven.
- A feed from a timer ISR while the worker task is dead hides the deadlock;
  feed from the worker, not from the timer.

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
| Static | `tools/wdt_budget.py` stage table against the longest call | Register model is the C6; names differ on other parts |
| Host | Stage arithmetic and RWDT clock-source tests in `tests/test_hardware_checkers.py` | Does not model the real blocking-call duration |
| Build | Pinned SDK/toolchain build and artifact metadata | Does not prove board wiring or peripheral operation |
| Hardware | Reset-reason log with the fired stage, under the slowest flash and network conditions | Applies only to the tested call set and clock source |

## Deliverable

Return the per-stage timeouts in ms, the longest guarded call with its source
(measured or estimated), the feed points and the reset-reason log format.
State what remains unknown until measured: the worst-case duration of each
guarded call on the production flash and network.

## References

- ESP-IDF programming guide: https://docs.espressif.com/projects/esp-idf/en/stable/
- Espressif technical documents: https://www.espressif.com/en/support/documents/technical-documents
- ESP32-C6 Technical Reference Manual v1.2, chapter 15 Watchdog Timers (stages, write key, flash boot, SWD): https://documentation.espressif.com/esp32-c6_technical_reference_manual_en.pdf
