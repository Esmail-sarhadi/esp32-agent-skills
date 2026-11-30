#!/usr/bin/env python3
"""Check that an RS-485 bus has a valid idle-bias and termination network.

An RS-485 receiver outputs a defined state only while the differential
voltage is outside +/-200 mV. With every driver tri-stated the bus floats,
the receiver output is random, and the UART sees a framing error or a stray
0xFF, or worse, a byte that looks like a Modbus address. Fail-safe bias
resistors fix that by holding the idle bus above +200 mV, and the termination
resistors at both ends keep that voltage defined instead of letting it ring.

This checks three things: the bias network actually produces more than 200 mV
across the terminated bus, the total load stays under the 32 unit-load limit,
and the termination is present at both ends and nowhere else.

Electrical figures are from TI SLLA070D (RS-422 and RS-485 Standards Overview),
which restates the TIA/EIA-485-A limits.

Usage:
    python tools/rs485_bias.py --vcc 3.3 --pull-up 560 --pull-down 560 --nodes 16
    python tools/rs485_bias.py --vcc 5 --pull-up 680 --pull-down 680 --nodes 32 --unit-load 0.125 --json
"""

from __future__ import annotations

import argparse
import json
import sys

# SLLA070D: receiver threshold, unit loads per bus, termination value, common-mode range.
THRESHOLD_MV = 200.0
MAX_UNIT_LOADS = 32.0
TERMINATION_OHM = 120.0
UNIT_LOAD_OHM = 12_000.0  # one unit load = 12 kOhm across A/B, SLLA070D section 2.2.1
COMMON_MODE_MIN_V = -7.0
COMMON_MODE_MAX_V = 12.0


def idle_voltage(vcc: float, r_pull_up: float, r_pull_down: float, nodes: int, unit_load: float) -> dict:
    """Thevenin model of the bias network loaded by both terminators and every node."""
    if vcc <= 0:
        raise ValueError("supply must be positive")
    if r_pull_up <= 0 or r_pull_down <= 0:
        raise ValueError("bias resistors must be positive")
    if nodes < 1:
        raise ValueError("at least one node is required")
    if unit_load <= 0:
        raise ValueError("unit load must be positive")

    r_terminators = TERMINATION_OHM / 2.0          # one at each end, in parallel
    r_nodes = UNIT_LOAD_OHM / (nodes * unit_load)  # every transceiver's input resistance
    r_parallel = 1.0 / (1.0 / r_terminators + 1.0 / r_nodes)
    r_total = r_pull_up + r_parallel + r_pull_down
    v_bus = vcc * r_parallel / r_total
    i_bias_ma = vcc / r_total * 1000.0
    return {
        "v_bus_mv": v_bus * 1000.0,
        "i_bias_ma": i_bias_ma,
        "r_parallel": r_parallel,
        "unit_loads": nodes * unit_load,
    }


def check(vcc: float, r_pull_up: float, r_pull_down: float, nodes: int, unit_load: float,
          terminated_ends: int = 2) -> dict:
    model = idle_voltage(vcc, r_pull_up, r_pull_down, nodes, unit_load)
    findings = []
    margin = model["v_bus_mv"] - THRESHOLD_MV
    if margin <= 0:
        findings.append(("error", "idle bus sits at %.0f mV, below the %.0f mV receiver threshold; "
                                 "tri-stated nodes output noise" % (model["v_bus_mv"], THRESHOLD_MV)))
    elif margin < THRESHOLD_MV * 0.5:
        findings.append(("warn", "idle bus at %.0f mV leaves only %.0f mV of margin over the %.0f mV "
                                 "threshold; resistor tolerance and common-mode shift will eat it"
                                 % (model["v_bus_mv"], margin, THRESHOLD_MV)))
    if model["unit_loads"] > MAX_UNIT_LOADS:
        findings.append(("error", "%.2f unit loads on the bus exceeds the 32 UL limit of TIA/EIA-485-A"
                                 % model["unit_loads"]))
    if terminated_ends < 2:
        findings.append(("warn", "termination at %d end(s); reflections on an unterminated long bus "
                                 "corrupt the first bytes of each frame" % terminated_ends))
    if terminated_ends > 2:
        findings.append(("error", "termination at %d ends; more than two loads the drivers below "
                                 "their 60 ohm drive capability" % terminated_ends))
    if r_pull_up != r_pull_down:
        findings.append(("warn", "pull-up %.0f and pull-down %.0f ohm are unequal; the bias is "
                                 "no longer symmetric around the common-mode point"
                                 % (r_pull_up, r_pull_down)))
    if vcc > COMMON_MODE_MAX_V:
        findings.append(("error", "%.1f V bias exceeds the +%.0f V common-mode limit" % (vcc, COMMON_MODE_MAX_V)))

    return {
        "v_bus_mv": model["v_bus_mv"],
        "margin_mv": margin,
        "i_bias_ma": model["i_bias_ma"],
        "unit_loads": model["unit_loads"],
        "terminated_ends": terminated_ends,
        "findings": findings,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check RS-485 fail-safe bias and termination (SLLA070D).")
    parser.add_argument("--vcc", type=float, default=3.3, help="bias supply in volts")
    parser.add_argument("--pull-up", type=float, required=True, help="resistor from A to VCC in ohms")
    parser.add_argument("--pull-down", type=float, required=True, help="resistor from B to GND in ohms")
    parser.add_argument("--nodes", type=int, required=True, help="transceivers on the bus")
    parser.add_argument("--unit-load", type=float, default=1.0,
                        help="input load of each transceiver: 1, 0.5, 0.25 or 0.125")
    parser.add_argument("--terminated-ends", type=int, default=2, help="how many bus ends carry 120 ohm")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        result = check(args.vcc, args.pull_up, args.pull_down, args.nodes, args.unit_load,
                       args.terminated_ends)
    except ValueError as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print("RS-485 bias: %.1f V, %d node(s) at %.3g UL, %d terminated end(s)"
          % (args.vcc, args.nodes, args.unit_load, args.terminated_ends))
    print("")
    print("  idle bus voltage  %.0f mV (threshold %.0f mV, margin %.0f mV)"
          % (result["v_bus_mv"], THRESHOLD_MV, result["margin_mv"]))
    print("  bias current      %.2f mA" % result["i_bias_ma"])
    print("  bus load          %.2f unit loads (limit %.0f)" % (result["unit_loads"], MAX_UNIT_LOADS))
    print("")
    for severity, message in result["findings"]:
        print("  %-5s %s" % (severity.upper(), message))
    if not result["findings"]:
        print("  OK     bias, load and termination are consistent")
    print("  figures from TI SLLA070D, which restates TIA/EIA-485-A")
    return 1 if any(sev == "error" for sev, _ in result["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
