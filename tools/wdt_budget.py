#!/usr/bin/env python3
"""Check that a watchdog timeout is longer than the longest task it guards.

A watchdog that fires during a legitimate flash write, OTA verification or
TLS handshake does not make the product safer; it makes it reboot in a loop in
the field. This turns the clock, the prescaler and the stage tick counts into
seconds, compares them against the longest blocking call in the task, and
flags the two mistakes that show up most: a stage 0 that is shorter than the
work it guards, and an RTC watchdog whose timeout silently halves when the
slow clock source changes.

The register model is the ESP32-C6 (TRM v1.2, chapters 14 and 15). The other
ESP32 family parts also count a clock divided by a prescaler up to a per-stage
hold value, so the arithmetic carries over, but the register names, the
prescaler width and the write key differ per part: check them in the TRM of
the chip you are using before copying a number from here.

Usage:
    python tools/wdt_budget.py --wdt mwdt --clock-mhz 80 --prescaler 1 --stages 2000000 --longest-ms 900
    python tools/wdt_budget.py --wdt rwdt --slow-khz 136 --stages 200000 80000 --longest-ms 400 --json
"""

from __future__ import annotations

import argparse
import json
import sys

# TRM v1.2 section 15.2.2.3: the value that unlocks the WDT registers.
WRITE_KEY = "0x50D83AA1"
# TRM v1.2 register 15.1..15.4: reset values of the four RWDT stage holds, in
# RTC_SLOW_CLK cycles. Stage 0 is further shifted by EFUSE_WDT_DELAY_SEL + 1,
# and the fuse reset value is 0 (TRM eFuse chapter), so the effective reset
# stage-0 hold is 400_000 cycles.
RWDT_RESET_HOLDS = (200_000, 80_000, 0xFFF, 0xFFF)
RWDT_STAGE0_FUSE_SHIFT = 0
# TRM v1.2 section 15.3: the Super Watchdog times out in slightly under a second.
SWD_TIMEOUT_S = 1.0


def stage_seconds(ticks: int, clock_hz: float, prescaler: int = 1) -> float:
    """One stage lasts ticks * prescaler clock cycles."""
    if ticks < 0:
        raise ValueError("stage ticks cannot be negative")
    if clock_hz <= 0:
        raise ValueError("clock frequency must be positive")
    if prescaler < 1 or prescaler > 0xFFFF:
        raise ValueError("prescaler is a 16-bit field, 1 to 65535")
    return ticks * prescaler / clock_hz


def budget(wdt: str, stages, longest_ms: float, clock_hz: float, prescaler: int) -> dict:
    """Return per-stage timeouts in ms and the findings against longest_ms."""
    if wdt not in ("mwdt", "rwdt"):
        raise ValueError("wdt must be mwdt or rwdt")
    if longest_ms < 0:
        raise ValueError("longest task time cannot be negative")
    if not stages:
        raise ValueError("at least one stage is required")
    if len(stages) > 4:
        raise ValueError("the watchdog has four stages")

    timeouts_ms = [stage_seconds(t, clock_hz, prescaler) * 1000.0 for t in stages]
    findings = []
    for index, ms in enumerate(timeouts_ms):
        if ms <= 0:
            findings.append(("error", "stage %d has a zero-length timeout, the watchdog fires "
                                      "immediately" % index))
        elif ms < longest_ms:
            findings.append(("error", "stage %d times out after %.0f ms but the longest guarded call "
                                      "takes %.0f ms; it will reboot mid-task"
                                      % (index, ms, longest_ms)))
        elif ms < longest_ms * 1.5:
            findings.append(("warn", "stage %d (%.0f ms) leaves less than 50%% headroom over the "
                                     "longest guarded call (%.0f ms)" % (index, ms, longest_ms)))

    if wdt == "rwdt":
        ratio = 136.0 / 32.768
        findings.append(("info", "RWDT counts RTC_SLOW_CLK: the same hold value lasts %.1fx longer "
                                 "on the 136 kHz RC than on a 32.768 kHz crystal, so a timeout that "
                                 "was tuned on one source is wrong on the other" % ratio))
        total = sum(timeouts_ms) / 1000.0
        if total < SWD_TIMEOUT_S:
            findings.append(("warn", "all four RWDT stages together take %.2f s, under the Super "
                                     "Watchdog's ~1 s period; SWD resets the chip before RWDT can act"
                                     % total))

    return {
        "wdt": wdt,
        "clock_hz": clock_hz,
        "prescaler": prescaler,
        "stage_ms": timeouts_ms,
        "longest_ms": longest_ms,
        "min_headroom": (min(timeouts_ms) / longest_ms) if longest_ms > 0 else None,
        "write_key": WRITE_KEY,
        "findings": findings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check watchdog stage timeouts against the longest guarded call.")
    parser.add_argument("--wdt", choices=("mwdt", "rwdt"), default="mwdt")
    parser.add_argument("--clock-mhz", type=float, default=80.0,
                        help="MWDT clock in MHz (PLL_F80M, RC_FAST or XTAL); ignored for rwdt")
    parser.add_argument("--slow-khz", type=float, default=136.0,
                        help="RTC_SLOW_CLK in kHz: 136 for the internal RC, 32.768 for a crystal")
    parser.add_argument("--prescaler", type=int, default=1, help="MWDT 16-bit prescaler (TIMG_WDT_CLK_PRESCALE)")
    parser.add_argument("--stages", type=int, nargs="+", required=True,
                        help="tick counts for stages 0..3 in order; fewer than four is allowed")
    parser.add_argument("--longest-ms", type=float, required=True,
                        help="longest single blocking call the watchdog guards, in ms")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    clock_hz = args.slow_khz * 1000.0 if args.wdt == "rwdt" else args.clock_mhz * 1e6
    prescaler = 1 if args.wdt == "rwdt" else args.prescaler  # RWDT has no prescaler
    try:
        result = budget(args.wdt, args.stages, args.longest_ms, clock_hz, prescaler)
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print("%s, %s clock, prescaler %d, %d stage(s)" % (
        args.wdt.upper(),
        ("%g kHz RTC_SLOW_CLK" % args.slow_khz) if args.wdt == "rwdt" else ("%g MHz" % args.clock_mhz),
        prescaler, len(args.stages)))
    print("")
    for index, (ticks, ms) in enumerate(zip(args.stages, result["stage_ms"])):
        print("  stage %d  %10d ticks  %10.0f ms" % (index, ticks, ms))
    print("")
    print("  longest guarded call  %.0f ms" % args.longest_ms)
    if result["min_headroom"] is not None:
        print("  minimum headroom      %.2fx" % result["min_headroom"])
    print("")
    for severity, message in result["findings"]:
        print("  %-5s %s" % (severity.upper(), message))
    print("  register writes need the key %s first (TRM 15.2.2.3)" % WRITE_KEY)
    return 1 if any(sev == "error" for sev, _ in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
