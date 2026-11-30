#!/usr/bin/env python3
"""Size the I2C pull-up resistors from the bus capacitance and the supply.

"4.7k should be fine" is why an I2C bus works on the bench with two devices
and stops working in the product with eight. The resistor has a window: too
small and it sinks more current than a device can pull low, too large and the
rise time misses the mode's limit and the clock stretches or bits corrupt.
This computes both edges of the window from NXP UM10204 Rev. 7.0 section 7.1
and tells you whether your value is inside it.

The formulas are the ones UM10204 prints:
    tr = 0.8473 x Rp x Cb                 (rise time, 0.3 VDD to 0.7 VDD)
    Rp(min) = (VDD - 0.4 V) / I_sink      (3 mA standard/fast, 20 mA fast-plus)

Usage:
    python tools/i2c_pullup.py --vdd 3.3 --cb-pf 100 --devices 4
    python tools/i2c_pullup.py --vdd 3.3 --cb-pf 200 --mode fast --rp 4.7 --json
"""

from __future__ import annotations

import argparse
import json
import sys

# UM10204 Rev. 7.0 Table 10: maximum rise time of SDA/SCL per mode.
RISE_TIME_NS = {"standard": 1000, "fast": 300, "fast-plus": 120}
# UM10204 Rev. 7.0 section 7.1: the sink current a device must tolerate at VOL = 0.4 V.
SINK_MA = {"standard": 3.0, "fast": 3.0, "fast-plus": 20.0}
VOL_V = 0.4
# UM10204 Rev. 7.0 Table 10: Cb limit per bus line.
CB_LIMIT_PF = {"standard": 400, "fast": 400, "fast-plus": 550}
# A conservative per-device pin plus trace allowance; replace with the sum of
# the pin capacitances in your devices' datasheets when you have them.
DEFAULT_DEVICE_PF = 10.0
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6,
       3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def window(vdd: float, cb_pf: float, mode: str) -> dict:
    """Return Rp_min and Rp_max in ohms, plus the rise-time constant."""
    if vdd <= 0:
        raise ValueError("VDD must be positive")
    if cb_pf <= 0:
        raise ValueError("bus capacitance must be positive")
    tr_s = RISE_TIME_NS[mode] * 1e-9
    cb_f = cb_pf * 1e-12
    rp_max = tr_s / (0.8473 * cb_f)
    rp_min = (vdd - VOL_V) / (SINK_MA[mode] * 1e-3)
    return {"rp_min": rp_min, "rp_max": rp_max, "rise_time_ns": RISE_TIME_NS[mode]}


def rise_time_ns(rp_ohm: float, cb_pf: float) -> float:
    """tr = 0.8473 x Rp x Cb; kOhm x pF gives ns, so ohm x pF is divided by 1000."""
    return 0.8473 * (rp_ohm / 1000.0) * cb_pf


def nearest_e24(value: float) -> float:
    scaled = value
    decade = 0
    while scaled >= 10:
        scaled /= 10.0
        decade += 1
    while scaled < 1:
        scaled *= 10.0
        decade -= 1
    best = min(E24, key=lambda v: abs(v - scaled))
    return best * (10 ** decade)


def check(vdd: float, cb_pf: float, mode: str, rp: float = None) -> dict:
    w = window(vdd, cb_pf, mode)
    findings = []
    if cb_pf > CB_LIMIT_PF[mode]:
        findings.append(("error", "bus capacitance %.0f pF exceeds the %s mode limit of %d pF; "
                                 "a repeater or bus segment is needed, no resistor fixes this"
                                 % (cb_pf, mode, CB_LIMIT_PF[mode])))
    if w["rp_min"] >= w["rp_max"]:
        findings.append(("error", "the resistor window is empty at %.0f pF: Rp must be under %.0f ohm "
                                 "for rise time and over %.0f ohm for sink current"
                                 % (cb_pf, w["rp_max"], w["rp_min"])))
    result = {
        "vdd": vdd, "cb_pf": cb_pf, "mode": mode,
        "rp_min": w["rp_min"], "rp_max": w["rp_max"],
        "suggested": nearest_e24((w["rp_min"] + w["rp_max"]) / 2.0) if w["rp_min"] < w["rp_max"] else None,
        "findings": findings,
    }
    if rp is not None:
        if rp <= 0:
            raise ValueError("Rp must be positive")
        tr = rise_time_ns(rp, cb_pf)
        result["rp"] = rp
        result["rise_time_ns"] = tr
        if rp < w["rp_min"]:
            findings.append(("error", "Rp %.2fk is below the %.2fk sink-current floor; a low "
                                     "cannot be driven to 0.4 V" % (rp * 1e-3, w["rp_min"] * 1e-3)))
        if rp > w["rp_max"]:
            findings.append(("error", "Rp %.2fk gives a %.0f ns rise time, over the %d ns %s limit"
                                     % (rp * 1e-3, tr, RISE_TIME_NS[mode], mode)))
        if not findings and tr > RISE_TIME_NS[mode] * 0.7:
            findings.append(("warn", "rise time %.0f ns uses more than 70%% of the %d ns budget; "
                                     "capacitance growth over temperature or cable length will "
                                     "eat the rest" % (tr, RISE_TIME_NS[mode])))
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Size I2C pull-up resistors from bus capacitance (UM10204).")
    parser.add_argument("--vdd", type=float, default=3.3, help="pull-up supply in volts")
    parser.add_argument("--cb-pf", type=float, default=None,
                        help="total bus capacitance per line in pF; omit to estimate from --devices")
    parser.add_argument("--devices", type=int, default=2, help="device count for the capacitance estimate")
    parser.add_argument("--mode", choices=tuple(RISE_TIME_NS), default="fast")
    parser.add_argument("--rp", type=float, default=None, help="the resistor you plan to use, in ohms (4700 = 4.7k)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    cb = args.cb_pf if args.cb_pf is not None else args.devices * DEFAULT_DEVICE_PF
    try:
        result = check(args.vdd, cb, args.mode, args.rp)
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print("%s mode, VDD %.2f V, %.0f pF per line%s" % (
        args.mode, args.vdd, cb,
        "" if args.cb_pf is not None else " (estimated from %d devices)" % args.devices))
    print("")
    print("  Rp window      %.2fk .. %.2fk" % (result["rp_min"] * 1e-3, result["rp_max"] * 1e-3))
    if result["suggested"]:
        print("  E24 suggestion %.2fk" % (result["suggested"] * 1e-3))
    if args.rp is not None:
        print("  your Rp        %.2fk -> rise time %.0f ns (limit %d ns)"
              % (args.rp * 1e-3, result["rise_time_ns"], RISE_TIME_NS[args.mode]))
    print("")
    for severity, message in result["findings"]:
        print("  %-5s %s" % (severity.upper(), message))
    if not result["findings"]:
        print("  OK     inside the window")
    print("  formulas from NXP UM10204 Rev. 7.0 section 7.1; replace the pin estimate with your "
          "devices' datasheets")
    return 1 if any(sev == "error" for sev, _ in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
