"""Job state machine for the HIL orchestration engine.

The state names and the invariant that a job can only be PASSED after
EVALUATING are part of the public contract. The whole point of the machine
is that a successful build or flash can never be reported as a passing test:
neither BUILT nor FLASHING has an edge to PASSED.

Transitions are data, so the orchestrator (Phase 5) validates against this
table instead of re-deriving the rules.
"""

from __future__ import annotations

from typing import Dict, FrozenSet

CREATED = "CREATED"
PREFLIGHT = "PREFLIGHT"
AWAITING_APPROVAL = "AWAITING_APPROVAL"
BUILDING = "BUILDING"
BUILT = "BUILT"
AWAITING_FLASH_APPROVAL = "AWAITING_FLASH_APPROVAL"
FLASHING = "FLASHING"
RUNNING = "RUNNING"
OBSERVING = "OBSERVING"
EVALUATING = "EVALUATING"
PASSED = "PASSED"
FAILED = "FAILED"
BLOCKED = "BLOCKED"
CANCELLED = "CANCELLED"
TIMED_OUT = "TIMED_OUT"

JOB_STATES = (
    CREATED,
    PREFLIGHT,
    AWAITING_APPROVAL,
    BUILDING,
    BUILT,
    AWAITING_FLASH_APPROVAL,
    FLASHING,
    RUNNING,
    OBSERVING,
    EVALUATING,
    PASSED,
    FAILED,
    BLOCKED,
    CANCELLED,
    TIMED_OUT,
)

TERMINAL_STATES: FrozenSet[str] = frozenset(
    {PASSED, FAILED, BLOCKED, CANCELLED, TIMED_OUT}
)

# PREFLIGHT -> BUILDING and BUILT -> FLASHING are the pre-approved shortcuts:
# a job created with approve_build / approve_flash never parks at the gate.
# The parking edges remain, for the default approve-nothing request.
# EVALUATING -> BUILDING is the bounded retry edge: a failed evaluation may
# propose a correction and rebuild. The retry budget itself is enforced by
# the job model, not by this table (Phase 5).
TRANSITIONS: Dict[str, FrozenSet[str]] = {
    CREATED: frozenset({PREFLIGHT, CANCELLED}),
    PREFLIGHT: frozenset({AWAITING_APPROVAL, BUILDING, BLOCKED, FAILED, CANCELLED}),
    AWAITING_APPROVAL: frozenset({BUILDING, CANCELLED}),
    BUILDING: frozenset({BUILT, FAILED, CANCELLED, TIMED_OUT}),
    BUILT: frozenset({AWAITING_FLASH_APPROVAL, FLASHING, CANCELLED}),
    AWAITING_FLASH_APPROVAL: frozenset({FLASHING, CANCELLED}),
    FLASHING: frozenset({RUNNING, FAILED, CANCELLED, TIMED_OUT}),
    RUNNING: frozenset({OBSERVING, FAILED, CANCELLED, TIMED_OUT}),
    OBSERVING: frozenset({EVALUATING, FAILED, CANCELLED, TIMED_OUT}),
    EVALUATING: frozenset({PASSED, FAILED, BUILDING, BLOCKED, CANCELLED, TIMED_OUT}),
    PASSED: frozenset(),
    FAILED: frozenset(),
    BLOCKED: frozenset(),
    CANCELLED: frozenset(),
    TIMED_OUT: frozenset(),
}


class InvalidTransition(ValueError):
    """Raised when a job tries to move along an edge that does not exist."""

    def __init__(self, source: str, target: str) -> None:
        super().__init__("invalid job transition %s -> %s" % (source, target))
        self.source = source
        self.target = target


def is_terminal(state: str) -> bool:
    return state in TERMINAL_STATES


def can_transition(source: str, target: str) -> bool:
    return target in TRANSITIONS.get(source, frozenset())


def transition(source: str, target: str) -> str:
    """Return the target when the edge exists, raise otherwise."""
    if source not in TRANSITIONS:
        raise InvalidTransition(source, target)
    if not can_transition(source, target):
        raise InvalidTransition(source, target)
    return target


def successors(state: str) -> FrozenSet[str]:
    return TRANSITIONS.get(state, frozenset())
