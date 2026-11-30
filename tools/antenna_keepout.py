#!/usr/bin/env python3
"""Check the mechanical keep-out around an ESP32 module antenna.

An antenna that works on the eval board and loses 20 dB inside a product did
not break; it was put next to metal, a battery or a screen. The Espressif
hardware design guidelines state the rule with one number: at least 15 mm of
clearance in all directions inside the housing. Everything else is a shape
rule: the antenna should hang off the board edge, the feed point at the edge,
no hollowed-out island in the middle of the board.

This takes the geometry you can measure before the enclosure is tooled, the
board outline, where the antenna sits, what is within 15 mm, and reports
which rules it breaks. It does not predict gain; it predicts whether the
first RF test will be a waste of the day.

Rules and the 15 mm figure: ESP Hardware Design Guidelines, "Positioning a
Module on a Base Board" and "RF" sections (esp32c6 chapter; the same module
rules are repeated for every ESP32 module chapter).

Usage:
    python tools/antenna_keepout.py --module-antenna-mm 14 --feed-from-edge 0 --clearance 15
    python tools/antenna_keepout.py --module-antenna-mm 14 --feed-from-edge 12 --clearance 8 --metal --json
"""

from __future__ import annotations

import argparse
import json
import sys

MIN_CLEARANCE_MM = 15.0   # guidelines: "a clearance of at least 15 mm is recommended in all directions"


def check(module_antenna_mm: float, feed_from_edge: float, clearance: float,
          metal: bool, battery: bool, hollowed: bool, copper_under: bool,
          ground_near: bool) -> dict:
    if module_antenna_mm <= 0:
        raise ValueError("antenna length must be positive")
    if feed_from_edge < 0:
        raise ValueError("feed distance cannot be negative")
    if clearance < 0:
        raise ValueError("clearance cannot be negative")

    antenna_overhang = module_antenna_mm - feed_from_edge
    findings = []
    if clearance < MIN_CLEARANCE_MM:
        findings.append(("error", "%.0f mm of clearance is under the %.0f mm the guidelines recommend "
                                 "in all directions inside the housing" % (clearance, MIN_CLEARANCE_MM)))
    if metal:
        findings.append(("error", "metal within the keep-out; a metal enclosure or shield detunes "
                                  "the antenna and can cost most of the range"))
    if battery:
        findings.append(("warn", "a battery inside the keep-out; keep it outside the 15 mm zone or "
                                 "expect a shifted match"))
    if hollowed:
        findings.append(("warn", "module placed in the board centre with a hollowed-out area; the "
                                 "guidelines say not to do this, place the antenna at the edge instead"))
    if copper_under:
        findings.append(("warn", "copper under the antenna; the guidelines remove it by cutting the "
                                 "board away on both sides of and below the antenna, and only state "
                                 "an explicit clear-all-layers rule for the IPEX connector"))
    if not ground_near:
        findings.append(("warn", "no ground copper with dense vias near the antenna feed; the "
                                 "guidelines ask for it"))
    if antenna_overhang <= 0 and not hollowed:
        findings.append(("error", "the whole antenna sits on the board (feed point %.0f mm from the "
                                  "edge); the guidelines place it off the edge, or cut the board "
                                  "away on both sides of and below it" % feed_from_edge))
    elif antenna_overhang < module_antenna_mm / 2.0 and not hollowed:
        findings.append(("warn", "only %.0f mm of a %.0f mm antenna hangs past the edge; the "
                                 "guidelines give no minimum for this, but less than half leaves "
                                 "most of the radiating element over board material"
                                 % (antenna_overhang, module_antenna_mm)))

    return {
        "antenna_overhang_mm": antenna_overhang,
        "clearance_mm": clearance,
        "findings": findings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check ESP32 module antenna keep-out (Espressif guidelines).")
    parser.add_argument("--module-antenna-mm", type=float, required=True,
                        help="length of the antenna area on the module, from the feed point to the tip")
    parser.add_argument("--feed-from-edge", type=float, required=True,
                        help="distance from the antenna feed point to the nearest board edge, in mm")
    parser.add_argument("--clearance", type=float, required=True,
                        help="free space around the antenna inside the housing, in mm")
    parser.add_argument("--metal", action="store_true", help="metal is inside the keep-out zone")
    parser.add_argument("--battery", action="store_true", help="a battery is inside the keep-out zone")
    parser.add_argument("--hollowed", action="store_true", help="module sits in a hollowed-out area of the board")
    parser.add_argument("--copper-under", action="store_true", help="copper or ground exists under the antenna")
    parser.add_argument("--ground-near", action="store_true",
                        help="ground copper with dense vias is placed near the antenna feed (recommended)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        result = check(args.module_antenna_mm, args.feed_from_edge, args.clearance,
                       args.metal, args.battery, args.hollowed, args.copper_under, args.ground_near)
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print("antenna %.0f mm, feed %.0f mm from the board edge, %.0f mm clearance in the housing"
          % (args.module_antenna_mm, args.feed_from_edge, args.clearance))
    print("")
    print("  overhang past the edge  %.0f mm" % result["antenna_overhang_mm"])
    print("")
    for severity, message in result["findings"]:
        print("  %-5s %s" % (severity.upper(), message))
    if not result["findings"]:
        print("  OK     every shape rule in the guidelines is met")
    print("  the 15 mm figure is the only number the guidelines give; the rest are shape rules, "
          "and the final product still needs a range test")
    return 1 if any(sev == "error" for sev, _ in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
