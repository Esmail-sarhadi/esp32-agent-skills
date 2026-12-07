"""Tests for the data-driven test engine.

The engine's job is one deterministic outcome per definition per controller.
These tests pin the outcome boundaries (PASSED / FAILED / INCONCLUSIVE /
TIMED_OUT / BLOCKED), the tolerance arithmetic, and the promise that a
definition is data: nothing in the engine knows any test id.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.engine import (  # noqa: E402
    RESULT_BLOCKED,
    RESULT_FAILED,
    RESULT_INCONCLUSIVE,
    RESULT_PASSED,
    RESULT_TIMED_OUT,
    TestDefinitionError,
    load_definition,
    load_definitions,
    run_test,
    validate_definition,
)

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))
DEFINITIONS = ROOT / "tests" / "definitions"

BASE_DEFINITION = {
    "schema_version": "1.0",
    "id": "inline-case",
    "version": "0.0.1",
    "description": "Inline definition built by a test.",
    "category": "gpio",
    "requirements": {"capabilities": ["power"]},
    "timeout_ms": 3000,
    "retries": 0,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["final-state"],
}


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_controller(fixtures=None):
    clock = FakeClock()
    if fixtures is None:
        fixtures = {"temp": Measurement(sensor_id="temp", unit="temperature_c",
                                        value=23.4)}
    controller = MockController(PROFILE, clock=clock, fixtures=fixtures)
    return controller, clock


def run(definition, controller=None, clock=None, profile=None, approved=False):
    if controller is None:
        controller, clock = make_controller()
    sleeper = (lambda ms: clock.advance(ms / 1000.0)) if clock else None
    return run_test(definition, controller, profile or PROFILE,
                    sleeper=sleeper, approved=approved)


def inline(**overrides):
    definition = copy_of(BASE_DEFINITION)
    definition.update(overrides)
    validate_definition(definition)
    return definition


def copy_of(value):
    import copy
    return copy.deepcopy(value)


class LoaderTests(unittest.TestCase):
    def test_committed_definitions_load(self):
        definitions = load_definitions(str(DEFINITIONS))
        self.assertEqual(
            [item["id"] for item in definitions],
            ["adc-bench-voltage", "boot-banner", "gpio-led-roundtrip",
             "power-enable-bounded", "sensor-temperature", "uart-boot-messages"],
        )

    def write(self, directory, name, definition):
        path = os.path.join(directory, name + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(definition, handle)
        return path

    def test_unknown_action_is_rejected(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "boot-banner.json")))
        definition["setup"] = [{"action": "shell.run", "params": {"cmd": "rm -rf /"}}]
        with self.assertRaises(TestDefinitionError) as caught:
            validate_definition(definition)
        self.assertIn("unknown action", str(caught.exception))

    def test_unknown_parameter_is_rejected(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "boot-banner.json")))
        definition["setup"] = [
            {"action": "power.enable", "params": {"max_duration_ms": 1000, "raw": "1"}}
        ]
        with self.assertRaises(TestDefinitionError) as caught:
            validate_definition(definition)
        self.assertIn("unknown parameter", str(caught.exception))

    def test_dangling_measurement_link_is_rejected(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json")))
        definition["observation"][0]["params"]["measurement"] = "nope"
        with self.assertRaises(TestDefinitionError) as caught:
            validate_definition(definition)
        self.assertIn("links unknown measurement", str(caught.exception))

    def test_duplicate_measurement_ids_are_rejected(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json")))
        definition["measurements"].append({"id": "led-level", "unit": "level",
                                           "expected_min": 0, "expected_max": 1})
        with self.assertRaises(TestDefinitionError) as caught:
            validate_definition(definition)
        self.assertIn("duplicate measurement", str(caught.exception))

    def test_inverted_expected_range_is_rejected(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json")))
        definition["measurements"][0]["expected_min"] = 2
        with self.assertRaises(TestDefinitionError) as caught:
            validate_definition(definition)
        self.assertIn("expected_min exceeds expected_max", str(caught.exception))

    def test_delay_without_duration_is_rejected(self):
        with self.assertRaises(TestDefinitionError) as caught:
            inline(stimulus=[{"action": "delay"}])
        self.assertIn("delay requires duration_ms", str(caught.exception))

    def test_filename_must_match_the_id(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "boot-banner.json")))
        definition["id"] = "renamed"
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write(tmp, "boot-banner", definition)
            with self.assertRaises(TestDefinitionError) as caught:
                load_definition(path)
        self.assertIn("does not match the file name", str(caught.exception))

    def test_delay_definition_is_valid_when_complete(self):
        definition = inline(stimulus=[{"action": "delay", "duration_ms": 10}])
        self.assertEqual(definition["id"], "inline-case")


class CommittedDefinitionRunsTests(unittest.TestCase):
    def test_every_committed_definition_passes_on_the_mock(self):
        for definition in load_definitions(str(DEFINITIONS)):
            with self.subTest(definition=definition["id"]):
                controller, clock = make_controller()
                outcome = run(definition, controller, clock, approved=True)
                self.assertEqual(outcome.result, RESULT_PASSED, outcome)

    def test_approval_required_definition_is_blocked_without_approval(self):
        definition = load_definition(str(DEFINITIONS / "power-enable-bounded.json"))
        outcome = run(definition, *make_controller())
        self.assertEqual(outcome.result, RESULT_BLOCKED)
        self.assertIn("requires explicit approval", " ".join(outcome.notes))

    def test_approval_gate_opens_with_approved_true(self):
        definition = load_definition(str(DEFINITIONS / "power-enable-bounded.json"))
        outcome = run(definition, *make_controller(), approved=True)
        self.assertEqual(outcome.result, RESULT_PASSED, outcome)

    def test_runs_are_deterministic(self):
        definition = load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json"))
        first = run(definition, *make_controller())
        second = run(definition, *make_controller())
        self.assertEqual(first.result, second.result)
        self.assertEqual(first.measurements, second.measurements)
        self.assertEqual([check["status"] for check in first.checks],
                         [check["status"] for check in second.checks])

    def test_cleanup_always_runs(self):
        definition = load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json"))
        controller, clock = make_controller()
        run(definition, controller, clock)
        self.assertEqual(controller.power_state(), "off")


class OutcomeTests(unittest.TestCase):
    def gpio_definition(self, expected_min, expected_max, tolerance_abs=0.0):
        definition = copy_of(load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json")))
        definition["measurements"][0].update({
            "expected_min": expected_min,
            "expected_max": expected_max,
            "tolerance_abs": tolerance_abs,
        })
        validate_definition(definition)
        return definition

    def test_value_out_of_range_fails(self):
        outcome = run(self.gpio_definition(0, 0))
        self.assertEqual(outcome.result, RESULT_FAILED)
        failed = [check for check in outcome.checks if check["status"] == "failed"]
        self.assertTrue(failed)

    def test_tolerance_extends_the_bounds(self):
        passed = run(self.gpio_definition(0.9, 0.9, tolerance_abs=0.1))
        self.assertEqual(passed.result, RESULT_PASSED, passed)
        failed = run(self.gpio_definition(0.9, 0.9, tolerance_abs=0.099))
        self.assertEqual(failed.result, RESULT_FAILED, failed)

    def test_measurement_that_is_never_observed_is_inconclusive(self):
        definition = inline(
            setup=[{"action": "power.enable", "params": {"max_duration_ms": 5000}}],
            observation=[{"source": "controller",
                          "params": {"action": "power.state", "expect": "on"}}],
            measurements=[{"id": "v", "unit": "V", "expected_min": 0, "expected_max": 1}],
        )
        outcome = run(definition)
        self.assertEqual(outcome.result, RESULT_INCONCLUSIVE)
        self.assertTrue(any("never observed" in note for note in outcome.notes))

    def test_missing_sensor_fixture_is_inconclusive(self):
        definition = load_definition(str(DEFINITIONS / "sensor-temperature.json"))
        controller, clock = make_controller(fixtures={})
        outcome = run(definition, controller, clock)
        self.assertEqual(outcome.result, RESULT_INCONCLUSIVE)
        self.assertIn("NOT_FOUND", " ".join(outcome.notes))

    def test_missing_capability_is_blocked(self):
        definition = inline(requirements={"capabilities": ["camera"]})
        outcome = run(definition)
        self.assertEqual(outcome.result, RESULT_BLOCKED)
        self.assertIn("camera", " ".join(outcome.notes))

    def test_board_mismatch_is_blocked(self):
        definition = load_definition(str(DEFINITIONS / "adc-bench-voltage.json"))
        other = dict(PROFILE, id="other-board")
        outcome = run(definition, profile=other)
        self.assertEqual(outcome.result, RESULT_BLOCKED)

    def test_soc_mismatch_is_blocked(self):
        definition = inline(requirements={"capabilities": ["power"],
                                          "socs": ["esp32c6"]})
        outcome = run(definition)
        self.assertEqual(outcome.result, RESULT_BLOCKED)

    def test_policy_refusal_is_blocked_and_cleanup_still_runs(self):
        definition = inline(
            setup=[{"action": "power.enable", "params": {"max_duration_ms": 5000}}],
            stimulus=[{"action": "gpio.write", "params": {"pin": 8, "value": 1}}],
            cleanup=[{"action": "power.disable"}],
        )
        controller, clock = make_controller()
        outcome = run(definition, controller, clock)
        self.assertEqual(outcome.result, RESULT_BLOCKED)
        self.assertEqual(controller.power_state(), "off")

    def test_declared_delay_over_timeout_is_timed_out(self):
        definition = inline(
            timeout_ms=500,
            stimulus=[{"action": "delay", "duration_ms": 600}],
        )
        outcome = run(definition)
        self.assertEqual(outcome.result, RESULT_TIMED_OUT)
        self.assertEqual(outcome.elapsed_ms, 600)

    def test_failed_cleanup_downgrades_a_pass(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "gpio-led-roundtrip.json")))
        definition["cleanup"] = [{"action": "gpio.write",
                                  "params": {"pin": 6, "value": 1}}]
        validate_definition(definition)
        outcome = run(definition, *make_controller())
        self.assertEqual(outcome.result, RESULT_INCONCLUSIVE)
        self.assertTrue(any("cleanup failed" in note for note in outcome.notes))

    def test_serial_mismatch_with_output_is_a_failure(self):
        definition = copy_of(load_definition(str(DEFINITIONS / "boot-banner.json")))
        definition["observation"][0]["params"]["contains"] = "banner-that-never-appears"
        validate_definition(definition)
        outcome = run(definition, *make_controller())
        self.assertEqual(outcome.result, RESULT_FAILED)

    def test_serial_with_no_output_is_inconclusive(self):
        definition = inline(
            observation=[{"source": "serial", "params": {"contains": "ready"}}]
        )
        outcome = run(definition, *make_controller())
        self.assertEqual(outcome.result, RESULT_INCONCLUSIVE)

    def test_power_state_expectation_fails_when_off(self):
        definition = inline(
            observation=[{"source": "controller",
                          "params": {"action": "power.state", "expect": "on"}}]
        )
        outcome = run(definition, *make_controller())
        self.assertEqual(outcome.result, RESULT_FAILED)


class EngineCommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "hil.engine", *args],
            capture_output=True, text=True, check=False, cwd=str(ROOT),
        )

    def test_committed_definitions_validate(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("all test definitions valid (6)", result.stdout)

    def test_broken_definition_fails_the_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "broken.json"), "w", encoding="utf-8") as handle:
                handle.write("{nope")
            result = self.run_cli(tmp)
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid test definitions", result.stderr)


if __name__ == "__main__":
    unittest.main()
