"""Contract tests for the HIL job state machine."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import states  # noqa: E402

MISSION_STATES = {
    "CREATED",
    "PREFLIGHT",
    "AWAITING_APPROVAL",
    "BUILDING",
    "BUILT",
    "AWAITING_FLASH_APPROVAL",
    "FLASHING",
    "RUNNING",
    "OBSERVING",
    "EVALUATING",
    "PASSED",
    "FAILED",
    "BLOCKED",
    "CANCELLED",
    "TIMED_OUT",
}


class StateMachineTests(unittest.TestCase):
    def test_mission_state_list_is_complete(self):
        self.assertEqual(set(states.JOB_STATES), MISSION_STATES)
        self.assertEqual(set(states.TRANSITIONS), MISSION_STATES)

    def test_every_successor_is_a_known_state(self):
        for source, targets in states.TRANSITIONS.items():
            for target in targets:
                with self.subTest(edge="%s->%s" % (source, target)):
                    self.assertIn(target, MISSION_STATES)

    def test_no_self_transitions(self):
        for source, targets in states.TRANSITIONS.items():
            self.assertNotIn(source, targets)

    def test_terminal_states_have_no_exits(self):
        for state in states.TERMINAL_STATES:
            self.assertEqual(states.successors(state), frozenset())
            self.assertTrue(states.is_terminal(state))

    def test_passed_is_only_reachable_after_evaluation(self):
        predecessors = {
            source for source, targets in states.TRANSITIONS.items()
            if states.PASSED in targets
        }
        self.assertEqual(predecessors, {states.EVALUATING})

    def test_build_or_flash_success_cannot_be_mistaken_for_passed(self):
        self.assertNotIn(states.PASSED, states.successors(states.BUILT))
        self.assertNotIn(states.PASSED, states.successors(states.FLASHING))
        self.assertNotIn(states.PASSED, states.successors(states.RUNNING))
        self.assertNotIn(states.PASSED, states.successors(states.OBSERVING))

    def test_every_active_state_can_be_cancelled(self):
        for state in MISSION_STATES - states.TERMINAL_STATES:
            with self.subTest(state=state):
                self.assertIn(states.CANCELLED, states.successors(state))

    def test_bounded_retry_edge_exists(self):
        self.assertIn(states.BUILDING, states.successors(states.EVALUATING))

    def test_transition_accepts_a_valid_edge(self):
        self.assertEqual(
            states.transition(states.CREATED, states.PREFLIGHT), states.PREFLIGHT
        )

    def test_transition_rejects_invalid_edges(self):
        with self.assertRaises(states.InvalidTransition):
            states.transition(states.CREATED, states.PASSED)
        with self.assertRaises(states.InvalidTransition):
            states.transition(states.PASSED, states.RUNNING)
        with self.assertRaises(states.InvalidTransition):
            states.transition("NOT_A_STATE", states.PASSED)

    def test_can_transition_is_side_effect_free(self):
        self.assertFalse(states.can_transition(states.BUILT, states.PASSED))
        self.assertTrue(states.can_transition(states.AWAITING_APPROVAL, states.BUILDING))


if __name__ == "__main__":
    unittest.main()
