"""Tests for the safety policy and the deterministic mock controller."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import schema as hs  # noqa: E402
from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import CAPABILITIES, Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.errors import Conflict, ControllerFault, NotFound, SafetyBlocked  # noqa: E402
from hil.safety.policy import SafetyPolicy  # noqa: E402

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_controller(**kwargs):
    clock = FakeClock()
    controller = MockController(PROFILE, clock=clock, **kwargs)
    return controller, clock


class FixtureProfileTests(unittest.TestCase):
    def test_fixture_profile_matches_the_schema(self):
        errors = hs.validate(
            PROFILE,
            hs.load_and_check(str(ROOT / "schemas" / "board-profile.schema.json")),
        )
        self.assertEqual(errors, [])


class SafetyPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = SafetyPolicy(PROFILE)

    def test_declared_pin_passes(self):
        self.assertEqual(self.policy.check_gpio_pin(4), "bidirectional")

    def test_reserved_pin_is_blocked(self):
        with self.assertRaises(SafetyBlocked):
            self.policy.check_gpio_pin(0)

    def test_undeclared_pin_is_blocked(self):
        with self.assertRaises(SafetyBlocked):
            self.policy.check_gpio_pin(6)

    def test_input_pin_cannot_be_driven(self):
        with self.assertRaises(SafetyBlocked):
            self.policy.check_gpio_write(8)

    def test_adc_pin_validation(self):
        self.assertEqual(self.policy.check_adc_pin(1), 1)
        with self.assertRaises(SafetyBlocked):
            self.policy.check_adc_pin(4)

    def test_power_duration_bounds(self):
        self.assertEqual(self.policy.check_power_duration(1000), 1000)
        for bad in (0, -5, 600001, True, "1000"):
            with self.subTest(value=bad):
                with self.assertRaises(SafetyBlocked):
                    self.policy.check_power_duration(bad)

    def test_resource_locks(self):
        self.policy.acquire("dut", "job-1")
        self.policy.acquire("dut", "job-1")  # re-entrant by the same owner
        with self.assertRaises(Conflict):
            self.policy.acquire("dut", "job-2")
        self.assertEqual(self.policy.holder("dut"), "job-1")
        self.policy.release("dut", "job-2")  # not the holder; no effect
        self.assertEqual(self.policy.holder("dut"), "job-1")
        self.policy.release("dut", "job-1")
        self.assertIsNone(self.policy.holder("dut"))


class MockControllerTests(unittest.TestCase):
    def test_identity_is_honest(self):
        controller, _ = make_controller()
        info = controller.info()
        self.assertEqual(info.kind, "mock")
        self.assertTrue(info.simulated)
        self.assertEqual(controller.capabilities(), set(CAPABILITIES))

    def test_power_defaults_to_off(self):
        controller, _ = make_controller()
        self.assertEqual(controller.power_state(), "off")
        with self.assertRaises(SafetyBlocked):
            controller.gpio_read(4)

    def test_power_enable_requires_and_enforces_a_bound(self):
        controller, clock = make_controller()
        for bad in (0, -1, 600001, True):
            with self.subTest(duration=bad):
                with self.assertRaises(SafetyBlocked):
                    controller.power_enable(bad)
        self.assertEqual(controller.power_enable(1000), "on")
        clock.advance(1.001)
        self.assertEqual(controller.power_state(), "off")

    def test_gpio_roundtrip_and_policy(self):
        controller, _ = make_controller()
        controller.power_enable(5000)
        self.assertEqual(controller.gpio_write(48, 1), 1)
        self.assertEqual(controller.gpio_read(48), 1)
        with self.assertRaises(SafetyBlocked):
            controller.gpio_write(6, 1)  # undeclared
        with self.assertRaises(SafetyBlocked):
            controller.gpio_write(8, 1)  # input-only
        with self.assertRaises(SafetyBlocked):
            controller.gpio_write(48, 2)

    def test_adc_reads_and_stimulus(self):
        controller, _ = make_controller()
        controller.power_enable(5000)
        self.assertEqual(controller.adc_read(1), 0.875)
        controller.stimulate("adc_voltage", {"pin": 1, "volts": 1.25}, 100)
        self.assertEqual(controller.adc_read(1), 1.25)
        with self.assertRaises(SafetyBlocked):
            controller.stimulate("adc_voltage", {"pin": 1, "volts": 5.0}, 100)

    def test_gpio_stimulus_feeds_reads(self):
        controller, _ = make_controller()
        controller.power_enable(5000)
        controller.stimulate("gpio_level", {"pin": 8, "value": 1}, 100)
        self.assertEqual(controller.gpio_read(8), 1)

    def test_reset_emits_the_banner(self):
        controller, _ = make_controller()
        with self.assertRaises(SafetyBlocked):
            controller.reset("hard")
        controller.power_enable(5000)
        self.assertEqual(controller.reset("hard"), "reset:hard")
        lines, next_index = controller.serial_logs(0, 10)
        self.assertIn("I (150) app: ready", lines)
        self.assertGreater(next_index, 0)
        with self.assertRaises(ControllerFault):
            controller.reset("soft")

    def test_serial_ring_is_bounded_and_indexes_stay_absolute(self):
        controller, _ = make_controller()
        controller.power_enable(60000)
        for index in range(2005):
            controller.stimulate("serial_inject", {"line": "line-%d" % index}, 0)
        # 2006 lines total (power-on + 2005), ring keeps the last 2000
        lines, next_index = controller.serial_logs(0, 5)
        self.assertEqual(len(lines), 5)
        self.assertEqual(next_index, 11)  # oldest retained line is #6
        lines, tail_index = controller.serial_logs(2000, 10)
        self.assertEqual(lines[-1], "line-2004")
        self.assertEqual(tail_index, 2006)

    def test_measurements_need_fixtures_and_power(self):
        fixture = Measurement(sensor_id="temp", unit="temperature_c", value=23.4)
        controller, _ = make_controller(fixtures={"temp": fixture})
        with self.assertRaises(SafetyBlocked):
            controller.measure("temp")
        controller.power_enable(5000)
        self.assertEqual(controller.measure("temp").value, 23.4)
        with self.assertRaises(NotFound):
            controller.measure("hum")

    def test_emergency_stop_overrides_everything(self):
        controller, _ = make_controller()
        controller.power_enable(5000)
        self.assertEqual(controller.emergency_stop(), "estop")
        self.assertEqual(controller.power_state(), "off")
        self.assertEqual(controller.health().status, "degraded")
        with self.assertRaises(SafetyBlocked):
            controller.power_enable(1000)
        with self.assertRaises(SafetyBlocked):
            controller.gpio_read(4)
        self.assertEqual(controller.power_disable(), "off")
        controller.clear_emergency_stop()
        self.assertEqual(controller.health().status, "ok")
        self.assertEqual(controller.power_enable(1000), "on")

    def test_stimulus_is_bounded(self):
        controller, _ = make_controller()
        controller.power_enable(5000)
        with self.assertRaises(SafetyBlocked):
            controller.stimulate("serial_inject", {"line": "x"}, 600001)
        with self.assertRaises(ControllerFault):
            controller.stimulate("laser", {}, 10)


if __name__ == "__main__":
    unittest.main()
