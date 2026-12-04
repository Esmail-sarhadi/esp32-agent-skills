"""Tests for the five hardware checkers added in 1.8: RTC slow clock, watchdog
budget, I2C pull-up, RS-485 bias and antenna keep-out.

Each checker is run as a subprocess the way a user or CI would run it, so the
exit code is part of the contract under test: non-zero only on a real problem.
"""

import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")


def run(tool, *args):
    return subprocess.run(
        [sys.executable, os.path.join(TOOLS, tool + ".py"), *args],
        capture_output=True, text=True, check=False,
    )


class RtcSlowClockTests(unittest.TestCase):
    def test_uncalibrated_rc_is_an_error(self):
        result = run("rtc_slow_clock", "--source", "rc", "--sleep-min", "10")
        self.assertEqual(result.returncode, 1)
        self.assertIn("uncalibrated RC slow clock", result.stdout)

    def test_calibrated_rc_passes_with_a_warning(self):
        result = run("rtc_slow_clock", "--source", "rc", "--sleep-min", "10", "--calibrated")
        self.assertEqual(result.returncode, 0)
        self.assertIn("WARN", result.stdout)
        self.assertIn("resync", result.stdout)

    def test_good_crystal_is_quiet(self):
        result = run("rtc_slow_clock", "--source", "xtal", "--sleep-min", "60", "--ppm", "20")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("WARN", result.stdout)
        self.assertNotIn("ERROR", result.stdout)

    def test_bad_crystal_warns(self):
        result = run("rtc_slow_clock", "--source", "xtal", "--sleep-min", "60", "--ppm", "80")
        self.assertEqual(result.returncode, 0)
        self.assertIn("load capacitors", result.stdout)

    def test_drift_arithmetic(self):
        sys.path.insert(0, TOOLS)
        try:
            import rtc_slow_clock
            result = rtc_slow_clock.drift(10, "xtal", 20.0, False)
        finally:
            sys.path.pop(0)
        # 10 min = 600 s, 20 ppm -> 12 ms
        self.assertAlmostEqual(result["error_seconds"], 0.012, places=5)
        self.assertAlmostEqual(result["drift_per_day_seconds"], 1.728, places=3)

    def test_negative_sleep_is_rejected(self):
        result = run("rtc_slow_clock", "--source", "rc", "--sleep-min", "-1")
        self.assertEqual(result.returncode, 2)

    def test_json_output(self):
        result = run("rtc_slow_clock", "--source", "xtal", "--sleep-min", "60", "--json")
        data = json.loads(result.stdout)
        self.assertEqual(data["source"], "xtal")
        self.assertEqual(data["findings"], [])


class WdtBudgetTests(unittest.TestCase):
    def test_stage_shorter_than_the_task_is_an_error(self):
        result = run("wdt_budget", "--wdt", "mwdt", "--clock-mhz", "80", "--stages", "2000000",
                     "--longest-ms", "900")
        self.assertEqual(result.returncode, 1)
        self.assertIn("reboot mid-task", result.stdout)

    def test_stage_with_headroom_passes(self):
        result = run("wdt_budget", "--wdt", "mwdt", "--clock-mhz", "80", "--stages", "80000000",
                     "--longest-ms", "900")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("ERROR", result.stdout)

    def test_thin_headroom_warns(self):
        # 80 MHz, 80_000_000 ticks = 1000 ms against a 900 ms call: 1.11x headroom
        result = run("wdt_budget", "--wdt", "mwdt", "--clock-mhz", "80", "--stages", "80000000",
                     "--longest-ms", "900")
        self.assertEqual(result.returncode, 0)
        self.assertIn("WARN", result.stdout)
        self.assertIn("headroom", result.stdout)

    def test_prescaler_multiplies_the_timeout(self):
        result = run("wdt_budget", "--wdt", "mwdt", "--clock-mhz", "80", "--prescaler", "2",
                     "--stages", "1000000", "--longest-ms", "1", "--json")
        stage_ms = json.loads(result.stdout)["stage_ms"][0]
        self.assertAlmostEqual(stage_ms, 25.0, places=3)

    def test_rwdt_counts_slow_clock_cycles(self):
        result = run("wdt_budget", "--wdt", "rwdt", "--slow-khz", "136", "--stages", "200000",
                     "--longest-ms", "1", "--json")
        stage_ms = json.loads(result.stdout)["stage_ms"][0]
        self.assertAlmostEqual(stage_ms, 200000 / 136.0, places=2)

    def test_rwdt_mentions_the_clock_source_trap(self):
        result = run("wdt_budget", "--wdt", "rwdt", "--stages", "200000", "--longest-ms", "1")
        self.assertIn("INFO", result.stdout)
        self.assertIn("RTC_SLOW_CLK", result.stdout)

    def test_more_than_four_stages_is_rejected(self):
        result = run("wdt_budget", "--wdt", "mwdt", "--stages", "1", "2", "3", "4", "5", "--longest-ms", "1")
        self.assertEqual(result.returncode, 2)

    def test_zero_stage_is_an_error(self):
        result = run("wdt_budget", "--wdt", "mwdt", "--stages", "0", "--longest-ms", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("zero-length", result.stdout)


class I2cPullupTests(unittest.TestCase):
    def test_window_matches_um10204_for_100pf_fast(self):
        sys.path.insert(0, TOOLS)
        try:
            import i2c_pullup
            w = i2c_pullup.window(3.3, 100.0, "fast")
        finally:
            sys.path.pop(0)
        # Rp(max) = 300 ns / (0.8473 x 100 pF) = 3.54 kOhm; Rp(min) = 2.9 V / 3 mA = 967 Ohm
        self.assertAlmostEqual(w["rp_max"], 3540.8, places=0)
        self.assertAlmostEqual(w["rp_min"], 966.67, places=1)

    def test_rise_time_uses_kohm_times_pf(self):
        sys.path.insert(0, TOOLS)
        try:
            import i2c_pullup
            self.assertAlmostEqual(i2c_pullup.rise_time_ns(2200.0, 100.0), 186.4, places=0)
        finally:
            sys.path.pop(0)

    def test_resistor_inside_the_window_passes(self):
        result = run("i2c_pullup", "--vdd", "3.3", "--cb-pf", "100", "--mode", "fast", "--rp", "2200")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("ERROR", result.stdout)

    def test_resistor_too_large_is_an_error(self):
        result = run("i2c_pullup", "--vdd", "3.3", "--cb-pf", "200", "--mode", "fast", "--rp", "4700")
        self.assertEqual(result.returncode, 1)
        self.assertIn("rise time", result.stdout)

    def test_resistor_too_small_is_an_error(self):
        result = run("i2c_pullup", "--vdd", "3.3", "--cb-pf", "100", "--mode", "fast", "--rp", "680")
        self.assertEqual(result.returncode, 1)
        self.assertIn("sink-current floor", result.stdout)

    def test_fast_plus_uses_the_20ma_sink(self):
        sys.path.insert(0, TOOLS)
        try:
            import i2c_pullup
            w = i2c_pullup.window(3.3, 100.0, "fast-plus")
        finally:
            sys.path.pop(0)
        self.assertAlmostEqual(w["rp_min"], 145.0, places=1)

    def test_capacitance_over_the_mode_limit_is_an_error(self):
        result = run("i2c_pullup", "--vdd", "3.3", "--cb-pf", "600", "--mode", "fast")
        self.assertEqual(result.returncode, 1)
        self.assertIn("repeater", result.stdout)

    def test_devices_estimate_feed_the_capacitance(self):
        result = run("i2c_pullup", "--vdd", "3.3", "--devices", "4", "--json")
        self.assertEqual(json.loads(result.stdout)["cb_pf"], 40.0)


class Rs485BiasTests(unittest.TestCase):
    def test_weak_bias_on_a_full_bus_is_an_error(self):
        result = run("rs485_bias", "--vcc", "3.3", "--pull-up", "560", "--pull-down", "560", "--nodes", "32")
        self.assertEqual(result.returncode, 1)
        self.assertIn("below the 200 mV receiver threshold", result.stdout)

    def test_strong_bias_passes(self):
        result = run("rs485_bias", "--vcc", "3.3", "--pull-up", "220", "--pull-down", "220", "--nodes", "16")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("ERROR", result.stdout)

    def test_unit_load_limit_is_enforced(self):
        result = run("rs485_bias", "--vcc", "5", "--pull-up", "330", "--pull-down", "330", "--nodes", "40",
                     "--unit-load", "1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("32 UL limit", result.stdout)

    def test_fractional_unit_loads_relax_the_limit(self):
        result = run("rs485_bias", "--vcc", "3.3", "--pull-up", "330", "--pull-down", "330", "--nodes", "64",
                     "--unit-load", "0.125", "--json")
        data = json.loads(result.stdout)
        self.assertEqual(data["unit_loads"], 8.0)
        self.assertFalse(any(sev == "error" for sev, _ in data["findings"]), data["findings"])

    def test_single_termination_warns(self):
        result = run("rs485_bias", "--vcc", "5", "--pull-up", "330", "--pull-down", "330", "--nodes", "4",
                     "--terminated-ends", "1")
        self.assertEqual(result.returncode, 0)
        self.assertIn("termination at 1 end", result.stdout)

    def test_three_terminations_is_an_error(self):
        result = run("rs485_bias", "--vcc", "5", "--pull-up", "330", "--pull-down", "330", "--nodes", "4",
                     "--terminated-ends", "3")
        self.assertEqual(result.returncode, 1)
        self.assertIn("more than two", result.stdout)

    def test_idle_voltage_thevenin(self):
        sys.path.insert(0, TOOLS)
        try:
            import rs485_bias
            # 60 || 1500 (2 nodes x 12k) = 57.7 Ohm; V = 3.3 x 57.7 / (330 + 57.7 + 330)
            model = rs485_bias.idle_voltage(3.3, 330.0, 330.0, 2, 1.0)
        finally:
            sys.path.pop(0)
        self.assertAlmostEqual(model["v_bus_mv"] / 1000.0, 3.3 * (60 * 6000 / 6060) / (330 + 60 * 6000 / 6060 + 330), places=6)


class AntennaKeepoutTests(unittest.TestCase):
    def test_fifteen_mm_and_edge_feed_passes(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "0",
                     "--clearance", "15", "--ground-near")
        self.assertEqual(result.returncode, 0)
        self.assertIn("OK", result.stdout)

    def test_clearance_under_fifteen_is_an_error(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "0", "--clearance", "8")
        self.assertEqual(result.returncode, 1)
        self.assertIn("under the 15 mm", result.stdout)

    def test_metal_inside_the_zone_is_an_error(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "0",
                     "--clearance", "20", "--metal")
        self.assertEqual(result.returncode, 1)
        self.assertIn("metal", result.stdout)

    def test_battery_is_a_warning_not_an_error(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "0",
                     "--clearance", "20", "--battery", "--ground-near")
        self.assertEqual(result.returncode, 0)
        self.assertIn("WARN", result.stdout)

    def test_mostly_on_board_antenna_warns(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "12",
                     "--clearance", "20", "--ground-near")
        self.assertEqual(result.returncode, 0)
        self.assertIn("hangs past the edge", result.stdout)

    def test_antenna_entirely_on_the_board_is_an_error(self):
        result = run("antenna_keepout", "--module-antenna-mm", "14", "--feed-from-edge", "20",
                     "--clearance", "20", "--ground-near")
        self.assertEqual(result.returncode, 1)
        self.assertIn("whole antenna sits on the board", result.stdout)

    def test_overhang_arithmetic(self):
        sys.path.insert(0, TOOLS)
        try:
            import antenna_keepout
            self.assertEqual(antenna_keepout.check(14, 4, 20, False, False, False, False, True)["antenna_overhang_mm"], 10)
        finally:
            sys.path.pop(0)


class NewToolsAreWiredIntoTheCliTests(unittest.TestCase):
    def test_every_new_tool_is_listed(self):
        result = subprocess.run([sys.executable, os.path.join(TOOLS, "esp32_skills_cli.py"), "--list"],
                                capture_output=True, text=True, check=False)
        for name in ("i2c-pullup", "rs485-bias", "wdt", "rtc-clock", "antenna"):
            self.assertIn(name, result.stdout)

    def test_cli_runs_a_new_tool(self):
        result = subprocess.run(
            [sys.executable, os.path.join(TOOLS, "esp32_skills_cli.py"), "wdt",
             "--wdt", "mwdt", "--stages", "1000", "--longest-ms", "100"],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1)

    def test_build_manifest_carries_the_new_modules(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "build_under_test", os.path.join(ROOT, "build.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name in ("i2c_pullup", "rs485_bias", "wdt_budget", "rtc_slow_clock", "antenna_keepout"):
            self.assertIn(name, module.MODULES)


if __name__ == "__main__":
    unittest.main()
