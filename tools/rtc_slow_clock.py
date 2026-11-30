#!/usr/bin/env python3
"""Check that the RTC slow clock drift stays inside the timekeeping budget.

"Add a 32.768 kHz crystal" is the fix people reach for, and it is often the
wrong one. The internal 136 kHz RC oscillator that keeps time in deep sleep has
a datasheet tolerance of several percent, which turns a 10 minute sleep into a
10 minute and 20 second sleep, which turns into a device that reports at the
wrong minute for its whole life. This turns the clock source and the sleep
period into a drift number, so the decision can be made before the BOM.

The figures are datasheet-typical for the ESP32-C6 and the classic ESP32. The
tolerance of the internal RC slow clock is the one that matters, and it is the
one Espressif does not publish as a single number, so it is an input with a
conservative default. Override it with the value you measured.

Usage:
    python tools/rtc_slow_clock.py --source rc --sleep-min 10
    python tools/rtc_slow_clock.py --source xtal --sleep-min 60 --ppm 20 --json
    python tools/rtc_slow_clock.py --source rc --sleep-min 5 --calibrated
"""

from __future__ import annotations

import argparse
import json
import sys

# Espressif lists the internal slow RC oscillator at 136 kHz for the C6 and
# calls it "RTC_SLOW_CLK" in the reset-and-clock chapter of the TRM. The
# datasheet does not publish a single tolerance number for it; the figure is
# process and temperature dependent. 5 % is a conservative working value, not
# a datasheet figure: measure your own part and pass it with --ppm.
DEFAULT_RC_PPM = 50_000.0
DEFAULT_XTAL_PPM = 20.0
# What the IDF calibration procedure leaves after it measures the RC slow
# clock against the fast clock: the residual is dominated by temperature, not
# by the initial tolerance. Also a working value, not a datasheet figure.
DEFAULT_CALIBRATED_RC_PPM = 1_000.0


def drift(sleep_minutes: float, source: str, ppm: float, calibrated: bool) -> dict:
    """Return the worst-case time error of one sleep period."""
    if sleep_minutes < 0:
        raise ValueError("sleep period cannot be negative")
    if ppm < 0:
        raise ValueError("ppm cannot be negative")
    if source not in ("rc", "xtal", "external"):
        raise ValueError("source must be rc, xtal or external")

    effective_ppm = DEFAULT_CALIBRATED_RC_PPM if (source == "rc" and calibrated) else ppm
    seconds = sleep_minutes * 60.0
    error_cal_s = seconds * effective_ppm / 1e6
    drift_per_day_s = 86_400.0 * effective_ppm / 1e6

    findings = []
    if source == "rc" and not calibrated:
        findings.append(("error", "uncalibrated RC slow clock drifts up to %.1f s per sleep of %g min"
                                " (%.0f ppm); an NTP-less node loses %.1f s per day"
                                 % (error_cal_s, sleep_minutes, ppm, drift_per_day_s)))
    if source == "rc" and calibrated and drift_per_day_s > 1.0:
        findings.append(("warn", "calibrated RC still drifts about %.1f s per day; resync with NTP or GPS "
                                 "at least once a day" % drift_per_day_s))
    if source == "xtal" and ppm > 50:
        findings.append(("warn", "crystal ppm %g exceeds 50 ppm; check the load capacitors against the "
                                 "crystal datasheet before blaming the part" % ppm))

    return {
        "source": source,
        "sleep_minutes": sleep_minutes,
        "ppm": ppm,
        "effective_ppm": effective_ppm,
        "error_seconds": error_cal_s,
        "error_ms_per_sleep": error_cal_s * 1000.0,
        "drift_per_day_seconds": drift_per_day_s,
        "findings": findings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check RTC slow clock drift against the timekeeping budget.")
    parser.add_argument("--source", choices=("rc", "xtal", "external"), default="rc",
                        help="rc = internal 136 kHz RC (default), xtal = 32.768 kHz crystal, external = clock "
                             "on XTAL_32K_P")
    parser.add_argument("--sleep-min", type=float, required=True, help="one deep-sleep period in minutes")
    parser.add_argument("--ppm", type=float, default=None,
                        help="tolerance of the clock source in ppm; defaults to %g for rc, %g for xtal"
                             % (DEFAULT_RC_PPM, DEFAULT_XTAL_PPM))
    parser.add_argument("--calibrated", action="store_true",
                        help="the RC slow clock was calibrated against the fast clock before sleep")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    ppm = args.ppm
    if ppm is None:
        ppm = DEFAULT_RC_PPM if args.source == "rc" else DEFAULT_XTAL_PPM

    try:
        result = drift(args.sleep_min, args.source, ppm, args.calibrated)
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    label = {"rc": "internal 136 kHz RC", "xtal": "32.768 kHz crystal", "external": "external clock"}[args.source]
    prefix = "calibrated " if args.calibrated and args.source == "rc" else ""
    print("%s%s slow clock, %g min sleep" % (prefix, label, args.sleep_min))
    print("")
    print("  error per sleep   %.1f s (%.0f ms)" % (result["error_seconds"], result["error_ms_per_sleep"]))
    print("  drift per day     %.1f s" % result["drift_per_day_seconds"])
    print("")
    for severity, message in result["findings"]:
        print("  %-5s %s" % (severity.upper(), message))
    print("  values are datasheet-typical, override them with your own measurements")
    return 1 if any(sev == "error" for sev, _ in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
