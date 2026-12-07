"""Tests for the HIL job orchestrator.

The orchestrator is where the mission's central promise is enforced: a
job can only end PASSED through EVALUATING, and only when every test run
produced passing evidence. These tests pin the full pipeline history, the
approval gates, the bounded retry edge, classification of failures, the
bench resource lock, and cancellation.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import schema as schema_mod  # noqa: E402
from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.errors import Conflict, InvalidRequest, NotFound  # noqa: E402
from hil.orchestrator import (  # noqa: E402
    BENCH_RESOURCE,
    DEFAULT_MAX_RETRIES,
    Orchestrator,
)

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))
API_SCHEMA = json.loads(
    (ROOT / "schemas" / "hil-api.schema.json").read_text(encoding="utf-8"))
DEFINITIONS = ROOT / "tests" / "definitions"

LOW_RISK_TESTS = ["boot-banner", "gpio-led-roundtrip"]

FAILING_DEFINITION = {
    "schema_version": "1.0",
    "id": "power-never-on",
    "version": "0.0.1",
    "description": "Observes power on although nothing enabled it.",
    "category": "power",
    "requirements": {"capabilities": ["power"]},
    "observation": [
        {"source": "controller", "params": {"state": "power.state", "expect": "on"}}
    ],
    "timeout_ms": 1000,
    "retries": 0,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["power-state"],
}

INCONCLUSIVE_DEFINITION = {
    "schema_version": "1.0",
    "id": "phantom-measurement",
    "version": "0.0.1",
    "description": "Declares a measurement that no observation ever fills.",
    "category": "adc",
    "requirements": {"capabilities": ["power"]},
    "observation": [
        {"source": "controller", "params": {"state": "power.state", "expect": "off"}}
    ],
    "measurements": [
        {"id": "phantom", "unit": "V", "expected_min": 1.0, "expected_max": 2.0}
    ],
    "timeout_ms": 1000,
    "retries": 0,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["phantom"],
}

SLOW_DEFINITION = {
    "schema_version": "1.0",
    "id": "slow-dwell",
    "version": "0.0.1",
    "description": "Dwells past its own timeout budget.",
    "category": "power",
    "requirements": {"capabilities": ["power"]},
    "stimulus": [{"action": "delay", "duration_ms": 600}],
    "timeout_ms": 500,
    "retries": 0,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["dwell"],
}

UNAPPROVABLE_DEFINITION = {
    "schema_version": "1.0",
    "id": "unbounded-power",
    "version": "0.0.1",
    "description": "Asks for a power burst the policy refuses.",
    "category": "power",
    "requirements": {"capabilities": ["power"]},
    "setup": [{"action": "power.enable", "params": {"max_duration_ms": 999999}}],
    "timeout_ms": 1000,
    "retries": 0,
    "safety": {"classification": "high", "requires_approval": True},
    "evidence_required": ["power-state"],
}

GATED_DEFINITION = {
    "schema_version": "1.0",
    "id": "needs-approval",
    "version": "0.0.1",
    "description": "A low-risk case flagged as requiring approval.",
    "category": "power",
    "requirements": {"capabilities": ["power"]},
    "observation": [
        {"source": "controller", "params": {"state": "power.state", "expect": "off"}}
    ],
    "timeout_ms": 1000,
    "retries": 0,
    "safety": {"classification": "medium", "requires_approval": True},
    "evidence_required": ["power-state"],
}


class FakeClock:
    def __init__(self, start=1000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def make_controller():
    clock = FakeClock()
    fixtures = {"temp": Measurement(sensor_id="temp", unit="temperature_c",
                                    value=23.4)}
    return MockController(PROFILE, clock=clock, fixtures=fixtures), clock


def make_orchestrator(definitions=None, controller=None, clock=None, **kwargs):
    if controller is None:
        controller, clock = make_controller()
    sleeper = (lambda ms: clock.advance(ms / 1000.0)) if clock else None
    orchestrator = Orchestrator(
        controller, PROFILE,
        definitions=definitions,
        definitions_dir=None if definitions else str(DEFINITIONS),
        sleeper=sleeper,
        now=lambda: "2026-12-04T12:00:00+00:00",
        **kwargs)
    return orchestrator, controller


def request(test_ids, board_id="mock-devkit", approve_build=True,
            approve_flash=True, max_retries=DEFAULT_MAX_RETRIES):
    return {
        "board_id": board_id,
        "test_ids": list(test_ids),
        "approve_build": approve_build,
        "approve_flash": approve_flash,
        "max_retries": max_retries,
    }


def states_of(job):
    return [entry["state"] for entry in job.history]


class HappyPathTests(unittest.TestCase):
    EXPECTED_HISTORY = [
        "CREATED", "PREFLIGHT", "BUILDING", "BUILT", "FLASHING",
        "RUNNING", "OBSERVING", "EVALUATING", "PASSED",
    ]

    def test_pre_approved_job_reaches_passed_with_full_history(self):
        orchestrator, controller = make_orchestrator()
        job = orchestrator.create_job(request(LOW_RISK_TESTS))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "PASSED")
        self.assertEqual(states_of(job), self.EXPECTED_HISTORY)
        self.assertEqual(job.evaluation_result, "PASSED")
        self.assertEqual(len(job.runs), 1)
        self.assertTrue(all(o.result == "PASSED"
                            for o in job.runs[0]), [o.result for o in job.runs[0]])
        self.assertIsNone(controller.policy.holder(BENCH_RESOURCE))

    def test_job_view_matches_the_api_schema(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"]))
        orchestrator.run(job.id)
        errors = schema_mod.validate(
            job.view(), {"$defs": API_SCHEMA["$defs"], "$ref": "#/$defs/job_view"})
        self.assertEqual(errors, [])

    def test_firmware_hash_is_deterministic_and_test_set_dependent(self):
        first, _ = make_orchestrator()
        second, _ = make_orchestrator()
        third, _ = make_orchestrator()
        job_a = first.create_job(request(["boot-banner"]))
        job_b = second.create_job(request(["boot-banner"]))
        job_c = third.create_job(request(["boot-banner", "gpio-led-roundtrip"]))
        for orchestrator, job in ((first, job_a), (second, job_b), (third, job_c)):
            orchestrator.run(job.id)
        self.assertEqual(job_a.firmware_hash, job_b.firmware_hash)
        self.assertNotEqual(job_a.firmware_hash, job_c.firmware_hash)

    def test_build_note_states_the_artifact_is_simulated(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"]))
        orchestrator.run(job.id)
        built = [e for e in job.history if e["state"] == "BUILT"][0]
        self.assertIn("simulated", built["note"])


class ApprovalGateTests(unittest.TestCase):
    def test_default_request_parks_at_build_gate(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"], approve_build=False))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "AWAITING_APPROVAL")
        self.assertEqual(states_of(job), ["CREATED", "PREFLIGHT", "AWAITING_APPROVAL"])
        self.assertIsNone(job.firmware_hash)
        self.assertIsNone(orchestrator.controller.policy.holder(BENCH_RESOURCE))

    def test_approvals_resume_through_both_gates(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(
            request(["boot-banner"], approve_build=False, approve_flash=False))
        orchestrator.run(job.id)
        orchestrator.approve(job.id, "build")
        self.assertEqual(job.state, "AWAITING_FLASH_APPROVAL")
        orchestrator.approve(job.id, "flash")
        self.assertEqual(job.state, "PASSED")
        self.assertEqual(states_of(job), [
            "CREATED", "PREFLIGHT", "AWAITING_APPROVAL", "BUILDING", "BUILT",
            "AWAITING_FLASH_APPROVAL", "FLASHING", "RUNNING", "OBSERVING",
            "EVALUATING", "PASSED",
        ])

    def test_approving_the_wrong_gate_is_a_conflict(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(
            request(["boot-banner"], approve_build=False, approve_flash=False))
        orchestrator.run(job.id)
        with self.assertRaises(Conflict):
            orchestrator.approve(job.id, "flash")
        self.assertEqual(job.state, "AWAITING_APPROVAL")

    def test_unknown_gate_name_is_an_invalid_request(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"], approve_build=False))
        orchestrator.run(job.id)
        with self.assertRaises(InvalidRequest):
            orchestrator.approve(job.id, "everything")

    def test_engine_level_approval_flags_do_not_open_the_job_gate(self):
        # The engine refuses requires_approval definitions without its flag;
        # the orchestrator passes approved=True only after the job gate. A
        # parked job must not run such a test by itself.
        orchestrator, _ = make_orchestrator(definitions=[GATED_DEFINITION])
        job = orchestrator.create_job(
            request(["needs-approval"], approve_build=False))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "AWAITING_APPROVAL")
        self.assertEqual(job.runs, [])
        orchestrator.approve(job.id, "build")
        self.assertEqual(job.state, "PASSED")


class PreflightTests(unittest.TestCase):
    def test_unknown_board_blocks_before_any_build(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"], board_id="other-board"))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertEqual(states_of(job), ["CREATED", "PREFLIGHT", "BLOCKED"])
        self.assertEqual(job.runs, [])

    def test_unknown_test_definition_blocks_with_its_name(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["no-such-test"]))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertIn("no-such-test", job.history[-1]["note"])

    def test_requirement_mismatch_blocks_with_the_reason(self):
        needs_spi = dict(FAILING_DEFINITION,
                         id="needs-spi",
                         requirements={"capabilities": ["spi"]})
        orchestrator, _ = make_orchestrator(definitions=[needs_spi])
        job = orchestrator.create_job(request(["needs-spi"]))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertIn("spi", job.history[-1]["note"])

    def test_bench_lock_conflict_blocks_and_names_the_holder(self):
        orchestrator, controller = make_orchestrator()
        controller.policy.acquire(BENCH_RESOURCE, "human-operator")
        job = orchestrator.create_job(request(["boot-banner"]))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertIn("human-operator", job.history[-1]["note"])
        controller.policy.release(BENCH_RESOURCE, "human-operator")


class EvaluationTests(unittest.TestCase):
    def test_failure_without_retry_budget_ends_failed(self):
        orchestrator, _ = make_orchestrator(definitions=[FAILING_DEFINITION])
        job = orchestrator.create_job(
            request(["power-never-on"], max_retries=0))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "FAILED")
        self.assertEqual(job.evaluation_result, "FAILED")
        self.assertEqual(job.classification, "firmware")
        self.assertEqual(job.retries_used, 0)
        self.assertEqual(job.corrections, [])

    def test_retry_is_bounded_and_records_each_correction(self):
        orchestrator, _ = make_orchestrator(definitions=[FAILING_DEFINITION])
        job = orchestrator.create_job(
            request(["power-never-on"], max_retries=2))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "FAILED")
        self.assertEqual(job.retries_used, 2)
        self.assertEqual(len(job.runs), 3)
        self.assertEqual([c["attempt"] for c in job.corrections], [1, 2])
        self.assertEqual(states_of(job).count("BUILDING"), 3)
        # The retry rebuild is the identical simulated artifact: no fake fix.
        first = [e for e in job.history if e["state"] == "BUILT"][0]["note"]
        last = [e for e in job.history if e["state"] == "BUILT"][-1]["note"]
        self.assertIn("reuses the identical simulated firmware", last)
        self.assertNotIn("reuses", first)

    def test_retry_can_resolve_after_a_transient_then_passes(self):
        orchestrator, controller = make_orchestrator(definitions=[FAILING_DEFINITION])
        # The observed fact (power state) changes between attempts: a retry
        # performs a fresh build and the second evaluation sees power on.
        orchestrator.on_transition = lambda job_id, source, target: (
            controller.power_enable(5000)
            if source == "EVALUATING" and target == "BUILDING" else None)
        job = orchestrator.create_job(request(["power-never-on"], max_retries=1))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "PASSED")
        self.assertEqual(job.retries_used, 1)
        self.assertEqual(job.runs[0][0].result, "FAILED")
        self.assertEqual(job.runs[1][0].result, "PASSED")

    def test_inconclusive_evidence_never_becomes_passed(self):
        orchestrator, _ = make_orchestrator(definitions=[INCONCLUSIVE_DEFINITION])
        job = orchestrator.create_job(request(["phantom-measurement"], max_retries=3))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "FAILED")
        self.assertEqual(job.evaluation_result, "INCONCLUSIVE")
        self.assertEqual(job.retries_used, 0)
        self.assertIn("INCONCLUSIVE", job.history[-1]["note"])

    def test_timeout_ends_timed_out_without_retry(self):
        orchestrator, _ = make_orchestrator(definitions=[SLOW_DEFINITION])
        job = orchestrator.create_job(request(["slow-dwell"], max_retries=3))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "TIMED_OUT")
        self.assertEqual(job.evaluation_result, "TIMED_OUT")
        self.assertEqual(job.retries_used, 0)

    def test_policy_refusal_ends_blocked_not_failed(self):
        orchestrator, _ = make_orchestrator(definitions=[UNAPPROVABLE_DEFINITION])
        job = orchestrator.create_job(request(["unbounded-power"], max_retries=2))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertEqual(job.retries_used, 0)
        self.assertEqual(job.evaluation_result, "PENDING")

    def test_cleanup_runs_and_the_lock_is_released_after_failure(self):
        orchestrator, controller = make_orchestrator(definitions=[FAILING_DEFINITION])
        job = orchestrator.create_job(request(["power-never-on"], max_retries=1))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "FAILED")
        self.assertFalse(controller.power_state() == "on")
        self.assertIsNone(controller.policy.holder(BENCH_RESOURCE))


class CancellationTests(unittest.TestCase):
    def test_cancel_from_a_hook_stops_the_pipeline(self):
        orchestrator, _ = make_orchestrator()

        def cancel_at_observation(job_id, source, target):
            if target == "OBSERVING":
                orchestrator.cancel(job_id, "stopped by operator")

        orchestrator.on_transition = cancel_at_observation
        job = orchestrator.create_job(request(LOW_RISK_TESTS))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "CANCELLED")
        self.assertEqual(job.runs, [])
        self.assertIsNone(orchestrator.controller.policy.holder(BENCH_RESOURCE))

    def test_cancel_parked_job_and_then_approval_is_a_conflict(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"], approve_build=False))
        orchestrator.run(job.id)
        orchestrator.cancel(job.id)
        self.assertEqual(job.state, "CANCELLED")
        with self.assertRaises(Conflict):
            orchestrator.approve(job.id, "build")
        self.assertEqual(job.state, "CANCELLED")

    def test_cancel_on_terminal_job_is_a_conflict(self):
        orchestrator, _ = make_orchestrator()
        job = orchestrator.create_job(request(["boot-banner"]))
        orchestrator.run(job.id)
        self.assertEqual(job.state, "PASSED")
        with self.assertRaises(Conflict):
            orchestrator.cancel(job.id)


class JobBookkeepingTests(unittest.TestCase):
    def test_get_unknown_job_raises_not_found(self):
        orchestrator, _ = make_orchestrator()
        with self.assertRaises(NotFound):
            orchestrator.get("0123456789abcdef0123456789abcdef")

    def test_create_job_validates_its_request(self):
        orchestrator, _ = make_orchestrator()
        base = request(["boot-banner"])
        cases = [
            dict(base, board_id=""),
            dict(base, test_ids=[]),
            dict(base, test_ids=["boot-banner", "boot-banner"]),
            dict(base, test_ids=[42]),
            dict(base, approve_build="yes"),
            dict(base, max_retries=6),
            dict(base, max_retries=True),
        ]
        for bad in cases:
            with self.assertRaises(InvalidRequest, msg=repr(bad)):
                orchestrator.create_job(bad)

    def test_resume_conflict_while_the_bench_is_held(self):
        orchestrator, controller = make_orchestrator()
        job = orchestrator.create_job(
            request(["boot-banner"], approve_build=False, approve_flash=False))
        orchestrator.run(job.id)
        controller.policy.acquire(BENCH_RESOURCE, "human-operator")
        try:
            with self.assertRaises(Conflict):
                orchestrator.approve(job.id, "build")
            self.assertEqual(job.state, "AWAITING_APPROVAL")
        finally:
            controller.policy.release(BENCH_RESOURCE, "human-operator")
        orchestrator.approve(job.id, "build")
        self.assertEqual(job.state, "AWAITING_FLASH_APPROVAL")


if __name__ == "__main__":
    unittest.main()
