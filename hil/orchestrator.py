"""Job orchestration: the agent workflow on top of the state machine.

A job moves through the mission pipeline: preflight -> (build approval) ->
mock build -> (flash approval) -> mock flash -> run tests -> observe ->
evaluate, with a bounded retry edge EVALUATING -> BUILDING that records a
correction proposal before each retry.

Two honesty rules shape the design:

- PASSED is only reachable from EVALUATING, and only when every test run
  returned PASSED. A successful build or flash is never evidence.
- The mock build artifact is deterministic (a hash of profile, tests and a
  fixed marker). A retry rebuilds the identical firmware; the correction
  is recorded, but no fake "fixed binary" is invented.

Everything is synchronous: driving a job holds the bench resource lock for
the duration of one ``run`` call, and approvals resume a parked job. The
background runner for slow physical adapters arrives with the adapters;
the state machine is the same one it will use.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from hil import engine as hil_engine
from hil import evidence as hil_evidence
from hil import states as st
from hil.errors import Conflict, InvalidRequest, NotFound
from hil.engine import TestRun

DEFAULT_MAX_RETRIES = 1
MAX_RETRIES = 5
BENCH_RESOURCE = "bench"
MOCK_FIRMWARE_MARKER = "mock-firmware-v1"


class _Stopped(Exception):
    """Internal: unwind the pipeline once a transition made the job terminal."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    board_id: str
    test_ids: List[str]
    max_retries: int
    approvals: Dict[str, bool]
    state: str = st.CREATED
    history: List[Dict[str, Any]] = field(default_factory=list)
    firmware_hash: Optional[str] = None
    runs: List[List[TestRun]] = field(default_factory=list)
    retries_used: int = 0
    corrections: List[Dict[str, Any]] = field(default_factory=list)
    evaluation_result: str = "PENDING"
    classification: Optional[str] = None
    evidence_path: Optional[str] = None

    def view(self) -> Dict[str, Any]:
        return {
            "job_id": self.id,
            "state": self.state,
            "history": [dict(entry) for entry in self.history],
        }


class Orchestrator:
    def __init__(self, controller, profile: Dict[str, Any], *,
                 definitions: Optional[List[Dict[str, Any]]] = None,
                 definitions_dir: Optional[str] = None,
                 sleeper: Optional[Callable[[int], None]] = None,
                 now: Optional[Callable[[], str]] = None,
                 evidence_dir: Optional[str] = None,
                 on_transition: Optional[Callable[[str, str, str], None]] = None):
        self.controller = controller
        self.profile = profile
        if definitions is None:
            definitions = hil_engine.load_definitions(
                definitions_dir or hil_engine.DEFAULT_DIR)
        self.definitions = {d["id"]: d for d in definitions}
        self.sleeper = sleeper
        self.now = now or _utc_now
        self.evidence_dir = evidence_dir
        self.on_transition = on_transition
        self.jobs: Dict[str, Job] = {}
        self._driving = False

    # -- public surface ---------------------------------------------------

    def create_job(self, request: Dict[str, Any]) -> Job:
        if not isinstance(request, dict):
            raise InvalidRequest("job request must be an object")
        board_id = request.get("board_id")
        test_ids = request.get("test_ids")
        approve_build = request.get("approve_build")
        approve_flash = request.get("approve_flash", False)
        max_retries = request.get("max_retries", DEFAULT_MAX_RETRIES)
        if not isinstance(board_id, str) or not board_id:
            raise InvalidRequest("board_id must be a non-empty string")
        if (not isinstance(test_ids, list) or not test_ids
                or not all(isinstance(t, str) and t for t in test_ids)):
            raise InvalidRequest("test_ids must be a non-empty list of test ids")
        if len(set(test_ids)) != len(test_ids):
            raise InvalidRequest("test_ids must not repeat")
        if not isinstance(approve_build, bool):
            raise InvalidRequest("approve_build must be true or false")
        if not isinstance(approve_flash, bool):
            raise InvalidRequest("approve_flash must be true or false")
        if (isinstance(max_retries, bool) or not isinstance(max_retries, int)
                or not 0 <= max_retries <= MAX_RETRIES):
            raise InvalidRequest("max_retries must be an integer between 0 and %d"
                                 % MAX_RETRIES)
        job = Job(
            id=uuid.uuid4().hex,
            board_id=board_id,
            test_ids=list(test_ids),
            max_retries=max_retries,
            approvals={"build": approve_build, "flash": approve_flash},
        )
        job.history.append({"state": st.CREATED, "at": self.now()})
        self.jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise NotFound("unknown job %r" % job_id)
        return job

    def cancel(self, job_id: str, note: str = "cancelled by request") -> Job:
        job = self.get(job_id)
        if st.is_terminal(job.state):
            raise Conflict("job %s is already %s" % (job.id, job.state))
        self._enter(job, st.CANCELLED, note)
        return job

    def approve(self, job_id: str, gate: str) -> Job:
        job = self.get(job_id)
        if gate not in ("build", "flash"):
            raise InvalidRequest("gate must be 'build' or 'flash'")
        if gate == "build":
            if job.state != st.AWAITING_APPROVAL:
                raise Conflict("job %s is %s, not awaiting build approval"
                               % (job.id, job.state))
        else:
            if job.state != st.AWAITING_FLASH_APPROVAL:
                raise Conflict("job %s is %s, not awaiting flash approval"
                               % (job.id, job.state))
        job.approvals[gate] = True
        return self.run(job.id)

    def run(self, job_id: str) -> Job:
        """Drive the job as far as it can go: to a gate or a terminal state."""
        job = self.get(job_id)
        if st.is_terminal(job.state) or self._parked(job):
            return job
        release_needed = False
        if job.state not in (st.CREATED, st.PREFLIGHT):
            self.controller.policy.acquire(BENCH_RESOURCE, job.id)
            release_needed = True
        self._driving = True
        try:
            try:
                if job.state == st.CREATED:
                    self._enter(job, st.PREFLIGHT, "preflight")
                if job.state == st.PREFLIGHT:
                    problem = self._preflight_error(job)
                    if problem:
                        self._enter(job, st.BLOCKED, problem)
                    else:
                        try:
                            self.controller.policy.acquire(BENCH_RESOURCE, job.id)
                            release_needed = True
                        except Conflict as error:
                            self._enter(job, st.BLOCKED,
                                        "bench resource busy: %s" % error)
                if not st.is_terminal(job.state):
                    self._drive(job)
            except _Stopped:
                pass
        finally:
            self._driving = False
            if release_needed:
                self.controller.policy.release(BENCH_RESOURCE, job.id)
        # A cancelled job is not a finished run: no evidence is written.
        if job.state in (st.PASSED, st.FAILED, st.BLOCKED, st.TIMED_OUT) \
                and self.evidence_dir is not None:
            job.evidence_path = hil_evidence.write_job_evidence(
                job, self.profile, self.controller, self.definitions,
                self.evidence_dir)
        return job

    # -- pipeline ---------------------------------------------------------

    def _parked(self, job: Job) -> bool:
        if job.state == st.AWAITING_APPROVAL and not job.approvals["build"]:
            return True
        if job.state == st.AWAITING_FLASH_APPROVAL and not job.approvals["flash"]:
            return True
        return False

    def _drive(self, job: Job) -> None:
        while not st.is_terminal(job.state):
            if job.state == st.PREFLIGHT:
                if job.approvals["build"]:
                    self._enter(job, st.BUILDING, "build pre-approved")
                else:
                    self._enter(job, st.AWAITING_APPROVAL,
                                "build approval required")
                    return
            if job.state == st.AWAITING_APPROVAL:
                self._enter(job, st.BUILDING, "build approved")
            if job.state == st.BUILDING:
                self._build_mock(job)
            if job.state == st.BUILT:
                if job.approvals["flash"]:
                    self._enter(job, st.FLASHING, "flash pre-approved")
                else:
                    self._enter(job, st.AWAITING_FLASH_APPROVAL,
                                "flash approval required")
                    return
            if job.state == st.AWAITING_FLASH_APPROVAL:
                self._enter(job, st.FLASHING, "flash approved")
            if job.state == st.FLASHING:
                self._enter(job, st.RUNNING,
                            "mock flash complete, no hardware write performed")
            if job.state == st.RUNNING:
                self._enter(job, st.OBSERVING, "collecting test evidence")
            if job.state == st.OBSERVING:
                self._execute_tests(job)
                self._enter(job, st.EVALUATING,
                            "evaluating %d test result(s)" % len(job.test_ids))
            if job.state == st.EVALUATING:
                if self._evaluate(job):
                    continue
                return
            return

    def _preflight_error(self, job: Job) -> Optional[str]:
        if job.board_id != self.profile.get("id"):
            return ("board %r is not attached (attached board is %r)"
                    % (job.board_id, self.profile.get("id")))
        missing = [t for t in job.test_ids if t not in self.definitions]
        if missing:
            return "unknown test definition(s): " + ", ".join(missing)
        for test_id in job.test_ids:
            reason = hil_engine.requirement_mismatch(
                self.definitions[test_id], self.controller, self.profile)
            if reason:
                return "test %r cannot run here: %s" % (test_id, reason)
        return None

    def _build_mock(self, job: Job) -> None:
        payload = json.dumps(
            {
                "kind": MOCK_FIRMWARE_MARKER,
                "profile": self.profile.get("id"),
                "profile_version": self.profile.get("version"),
                "tests": sorted(job.test_ids),
            },
            sort_keys=True,
        )
        job.firmware_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        note = "mock build %s (simulated artifact, no compiler executed)" % (
            job.firmware_hash[:12])
        if job.retries_used:
            note += "; retry %d reuses the identical simulated firmware" % (
                job.retries_used)
        self._enter(job, st.BUILT, note)

    def _execute_tests(self, job: Job) -> None:
        outcomes: List[TestRun] = []
        for test_id in job.test_ids:
            if st.is_terminal(job.state):
                raise _Stopped()
            outcome = hil_engine.run_test(
                self.definitions[test_id], self.controller, self.profile,
                sleeper=self.sleeper, approved=True,
            )
            outcomes.append(outcome)
            if st.is_terminal(job.state):
                raise _Stopped()
        job.runs.append(outcomes)

    def _evaluate(self, job: Job) -> bool:
        """Classify this attempt; return True when a bounded retry begins."""
        outcomes = job.runs[-1]
        summary = ", ".join("%s=%s" % (o.test_id, o.result) for o in outcomes)
        blocked = [o for o in outcomes if o.result == hil_engine.RESULT_BLOCKED]
        timed = [o for o in outcomes if o.result == hil_engine.RESULT_TIMED_OUT]
        failed = [o for o in outcomes if o.result == hil_engine.RESULT_FAILED]
        inconclusive = [o for o in outcomes
                        if o.result == hil_engine.RESULT_INCONCLUSIVE]
        if blocked:
            job.classification = "setup-or-policy"
            self._enter(job, st.BLOCKED,
                        "a test was refused, not executed: " + summary)
            return False
        if timed:
            job.evaluation_result = "TIMED_OUT"
            self._enter(job, st.TIMED_OUT, summary)
            return False
        if failed:
            job.classification = "firmware"
            if job.retries_used < job.max_retries:
                job.retries_used += 1
                failing = [o.test_id for o in failed]
                correction = {
                    "attempt": job.retries_used,
                    "failing_tests": failing,
                    "proposal": "correct the firmware behind: " + ", ".join(failing),
                }
                job.corrections.append(correction)
                self._enter(
                    job, st.BUILDING,
                    "retry %d/%d for %s" % (job.retries_used, job.max_retries,
                                            ", ".join(failing)))
                return True
            job.evaluation_result = "FAILED"
            self._enter(job, st.FAILED,
                        "failures remain after %d retry(ies): %s"
                        % (job.retries_used, summary))
            return False
        if inconclusive:
            job.evaluation_result = "INCONCLUSIVE"
            self._enter(job, st.FAILED,
                        "evaluation INCONCLUSIVE and PASSED requires evidence: "
                        + summary)
            return False
        job.evaluation_result = "PASSED"
        self._enter(job, st.PASSED, summary)
        return False

    # -- transitions ------------------------------------------------------

    def _enter(self, job: Job, target: str, note: Optional[str] = None) -> None:
        source = job.state
        st.transition(source, target)
        job.state = target
        entry: Dict[str, Any] = {"state": target, "at": self.now()}
        if note is not None:
            entry["note"] = note
        job.history.append(entry)
        if self.on_transition is not None:
            self.on_transition(job.id, source, target)
        if self._driving and st.is_terminal(job.state):
            raise _Stopped()
