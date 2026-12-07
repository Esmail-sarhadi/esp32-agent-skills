"""Data-driven test engine.

A test definition (schemas/test-definition.schema.json) is a declarative
script: preconditions, setup, stimulus, observations, measurements, cleanup.
This module binds one definition to one controller and one board profile
and produces a single deterministic outcome:

    PASSED        every observation satisfied the definition
    FAILED        the evidence contradicts the definition
    INCONCLUSIVE  evidence is missing or cannot be trusted (no fixtures,
                  adapter fault, failed cleanup)
    TIMED_OUT     the declared delay budget exceeded timeout_ms
    BLOCKED       the definition does not fit this board/controller, or the
                  safety policy refused a step

PASSED here means "the observations matched", not "the firmware passed":
only the orchestrator (Phase 5) may promote a job to PASSED, and only an
evidence record (Phase 6) can make a result citable.

The vocabulary is closed on purpose. Actions map to controller methods one
to one; definitions cannot name shell commands, files or URLs.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from hil import schema as hschema
from hil.errors import (
    ControllerFault,
    HilError,
    InvalidPin,
    NotFound,
    SafetyBlocked,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "schemas", "test-definition.schema.json")
DEFAULT_DIR = os.path.join(ROOT, "tests", "definitions")

RESULT_PASSED = "PASSED"
RESULT_FAILED = "FAILED"
RESULT_INCONCLUSIVE = "INCONCLUSIVE"
RESULT_TIMED_OUT = "TIMED_OUT"
RESULT_BLOCKED = "BLOCKED"

# action -> required params and their primitive type name
_STEP_ACTIONS = {
    "power.enable": {"max_duration_ms": "int"},
    "power.disable": {},
    "reset": {"method": "str"},
    "gpio.write": {"pin": "int", "value": "int"},
    "delay": {},
    "stimulus.gpio_level": {"pin": "int", "value": "int"},
    "stimulus.adc_voltage": {"pin": "int", "volts": "number"},
    "stimulus.serial_inject": {"line": "str"},
}

_OBSERVATIONS = {
    "serial": {"contains": "str"},
    "gpio": {"pin": "int"},
    "adc": {"pin": "int"},
    "sensor": {"sensor_id": "str"},
    "controller": {"action": "str", "expect": "str"},
}

_STEP_LISTS = ("preconditions", "setup", "stimulus", "cleanup")


class TestDefinitionError(ValueError):
    pass


class _TimedOut(Exception):
    pass


@dataclass
class TestRun:
    test_id: str
    result: str = RESULT_INCONCLUSIVE
    checks: List[Dict[str, Any]] = field(default_factory=list)
    measurements: Dict[str, float] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    elapsed_ms: int = 0


def _type_ok(value: Any, type_name: str) -> bool:
    if type_name == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if type_name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, str)


def _check_params(where: str, params: Any, spec: Dict[str, str],
                  optional: tuple = ()) -> List[str]:
    errors = []
    if not isinstance(params, dict):
        return ["%s: params must be an object" % where]
    for name, type_name in spec.items():
        if name not in params:
            if name not in optional:
                errors.append("%s: missing parameter %r" % (where, name))
        elif not _type_ok(params[name], type_name):
            errors.append("%s: parameter %r must be a %s" % (where, name, type_name))
    for name in params:
        if name not in spec:
            errors.append("%s: unknown parameter %r" % (where, name))
    return errors


def _semantic_errors(definition: Dict[str, Any]) -> List[str]:
    errors: List[str] = []

    for section in _STEP_LISTS:
        for index, step in enumerate(definition.get(section, []) or []):
            where = "%s[%d]" % (section, index)
            action = step.get("action")
            if action not in _STEP_ACTIONS:
                errors.append("%s: unknown action %r" % (where, action))
                continue
            errors.extend(_check_params(where, step.get("params", {}),
                                        _STEP_ACTIONS[action]))
            if action == "delay":
                if not _type_ok(step.get("duration_ms"), "int"):
                    errors.append("%s: delay requires duration_ms" % where)

    measurement_ids = set()
    for index, measurement in enumerate(definition.get("measurements", []) or []):
        where = "measurements[%d]" % index
        mid = measurement.get("id")
        if mid in measurement_ids:
            errors.append("%s: duplicate measurement id %r" % (where, mid))
        measurement_ids.add(mid)
        if measurement.get("expected_min", 0) > measurement.get("expected_max", 0):
            errors.append("%s: expected_min exceeds expected_max" % where)

    for index, observation in enumerate(definition.get("observation", []) or []):
        where = "observation[%d]" % index
        source = observation.get("source")
        if source not in _OBSERVATIONS:
            errors.append("%s: unknown source %r" % (where, source))
            continue
        params = observation.get("params", {})
        spec = dict(_OBSERVATIONS[source])
        spec["measurement"] = "str"
        errors.extend(_check_params(where, params, spec, optional=("measurement",)))
        linked = params.get("measurement") if isinstance(params, dict) else None
        if linked is not None and linked not in measurement_ids:
            errors.append("%s: links unknown measurement %r" % (where, linked))
        if source == "controller" and isinstance(params, dict):
            if params.get("action") != "power.state":
                errors.append("%s: controller observation supports power.state only"
                              % where)
            if params.get("expect") not in ("on", "off"):
                errors.append("%s: expect must be 'on' or 'off'" % where)
    return errors


def validate_definition(definition: Dict[str, Any], *,
                        schema: Optional[Dict[str, Any]] = None,
                        expected_id: Optional[str] = None) -> Dict[str, Any]:
    schema = schema or hschema.load_and_check(SCHEMA_PATH)
    errors = hschema.validate(definition, schema)
    if not errors and expected_id is not None and definition.get("id") != expected_id:
        errors = ["id %r does not match the file name %r"
                  % (definition.get("id"), expected_id)]
    if not errors:
        errors = _semantic_errors(definition)
    if errors:
        raise TestDefinitionError("; ".join(errors))
    return definition


def load_definition(path: str, *,
                    schema: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    stem = os.path.splitext(os.path.basename(path))[0]
    with open(path, "r", encoding="utf-8") as handle:
        definition = json.load(handle)
    return validate_definition(definition, schema=schema, expected_id=stem)


def load_definitions(directory: str = DEFAULT_DIR,
                     *, schema: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    schema = schema or hschema.load_and_check(SCHEMA_PATH)
    if not os.path.isdir(directory):
        raise TestDefinitionError("test definition directory %r does not exist"
                                  % directory)
    definitions = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json"):
            definitions.append(load_definition(os.path.join(directory, name),
                                               schema=schema))
    if not definitions:
        raise TestDefinitionError("no test definitions found in %r" % directory)
    return definitions


def _real_sleep(duration_ms: int) -> None:
    if duration_ms > 0:
        time.sleep(duration_ms / 1000.0)


def requirement_mismatch(definition: Dict[str, Any], controller,
                          profile: Dict[str, Any]) -> Optional[str]:
    requirements = definition.get("requirements", {})
    available = controller.capabilities()
    missing = [name for name in requirements.get("capabilities", [])
               if name not in available]
    if missing:
        return "controller lacks capabilities: %s" % ", ".join(sorted(missing))
    boards = requirements.get("boards")
    if boards and profile.get("id") not in boards:
        return "definition targets boards %s, not %r" % (boards, profile.get("id"))
    socs = requirements.get("socs")
    if socs and profile.get("soc") not in socs:
        return "definition targets SoCs %s, not %r" % (socs, profile.get("soc"))
    return None


class _Run:
    def __init__(self, definition: Dict[str, Any], controller,
                 sleeper, serial_start: int) -> None:
        self.definition = definition
        self.controller = controller
        self.sleeper = sleeper
        self.serial_start = serial_start
        self.outcome = TestRun(test_id=definition["id"])

    def advance(self, duration_ms: int) -> None:
        self.outcome.elapsed_ms += duration_ms
        if self.outcome.elapsed_ms >= self.definition["timeout_ms"]:
            raise _TimedOut("declared delays exceeded timeout_ms=%d"
                            % self.definition["timeout_ms"])
        self.sleeper(duration_ms)

    def execute(self, step: Dict[str, Any]) -> None:
        action = step["action"]
        params = step.get("params", {})
        duration_ms = step.get("duration_ms", 0)
        controller = self.controller
        if action == "power.enable":
            controller.power_enable(params["max_duration_ms"])
        elif action == "power.disable":
            controller.power_disable()
        elif action == "reset":
            controller.reset(params["method"])
        elif action == "gpio.write":
            controller.gpio_write(params["pin"], params["value"])
        elif action == "delay":
            self.advance(duration_ms)
        elif action == "stimulus.gpio_level":
            controller.stimulate("gpio_level",
                                 {"pin": params["pin"], "value": params["value"]},
                                 duration_ms)
        elif action == "stimulus.adc_voltage":
            controller.stimulate("adc_voltage",
                                 {"pin": params["pin"], "volts": params["volts"]},
                                 duration_ms)
        elif action == "stimulus.serial_inject":
            controller.stimulate("serial_inject", {"line": params["line"]},
                                 duration_ms)
        else:  # the loader makes this unreachable
            raise ControllerFault("unknown action %r" % (action,))

    def observe(self) -> None:
        outcome = self.outcome
        for index, observation in enumerate(self.definition.get("observation", [])):
            source = observation["source"]
            params = observation.get("params", {})
            linked = params.get("measurement")
            where = "observation[%d]" % index
            if source == "serial":
                lines, _ = self.controller.serial_logs(self.serial_start, 500)
                if not lines:
                    outcome.checks.append({
                        "check": where, "kind": "serial",
                        "contains": params["contains"], "status": "inconclusive",
                        "detail": "no serial output since the run started",
                    })
                elif any(params["contains"] in line for line in lines):
                    outcome.checks.append({
                        "check": where, "kind": "serial",
                        "contains": params["contains"], "status": "ok",
                    })
                else:
                    outcome.checks.append({
                        "check": where, "kind": "serial",
                        "contains": params["contains"], "status": "failed",
                        "detail": "%d line(s) seen, none matched" % len(lines),
                    })
            elif source == "controller":
                actual = self.controller.power_state()
                status = "ok" if actual == params["expect"] else "failed"
                outcome.checks.append({
                    "check": where, "kind": "power.state",
                    "expected": params["expect"], "observed": actual,
                    "status": status,
                })
            else:
                if source == "gpio":
                    value = float(self.controller.gpio_read(params["pin"]))
                elif source == "adc":
                    value = float(self.controller.adc_read(params["pin"]))
                else:  # sensor
                    value = float(self.controller.measure(params["sensor_id"]).value)
                outcome.checks.append({
                    "check": where, "kind": source,
                    "measurement": linked, "observed": value, "status": "observed",
                })
                if linked is not None:
                    outcome.measurements[linked] = value

    def evaluate(self) -> List[Dict[str, Any]]:
        outcome = self.outcome
        checks = []
        for measurement in self.definition.get("measurements", []):
            mid = measurement["id"]
            if mid not in outcome.measurements:
                outcome.notes.append("measurement %r was never observed" % mid)
                checks.append({"measurement": mid, "status": "inconclusive"})
                continue
            observed = outcome.measurements[mid]
            absolute = measurement.get("tolerance_abs", 0.0)
            relative = measurement.get("tolerance_rel_percent", 0.0)
            low = (measurement["expected_min"] - absolute
                   - abs(measurement["expected_min"]) * relative / 100.0)
            high = (measurement["expected_max"] + absolute
                    + abs(measurement["expected_max"]) * relative / 100.0)
            ok = low <= observed <= high
            checks.append({
                "measurement": mid, "observed": observed,
                "allowed": [low, high], "status": "ok" if ok else "failed",
            })
        return checks


_ERROR_RESULTS = {
    SafetyBlocked: RESULT_BLOCKED,
    InvalidPin: RESULT_BLOCKED,
    NotFound: RESULT_INCONCLUSIVE,
    ControllerFault: RESULT_INCONCLUSIVE,
}


def run_test(definition: Dict[str, Any], controller, profile: Dict[str, Any],
             *, sleeper=None, approved: bool = False) -> TestRun:
    sleeper = sleeper or _real_sleep
    run = _Run(definition, controller, sleeper, 0)
    reason = requirement_mismatch(definition, controller, profile)
    if not reason and definition["safety"].get("requires_approval") and not approved:
        reason = "definition requires explicit approval before it may run"
    if reason:
        run.outcome.result = RESULT_BLOCKED
        run.outcome.notes.append(reason)
        return run.outcome

    _, serial_start = controller.serial_logs(0, 0)
    run.serial_start = serial_start
    run.outcome.result = RESULT_PASSED

    try:
        for section in ("preconditions", "setup", "stimulus"):
            for step in definition.get(section, []):
                run.execute(step)
        run.observe()
    except _TimedOut as error:
        run.outcome.result = RESULT_TIMED_OUT
        run.outcome.notes.append(str(error))
    except HilError as error:
        run.outcome.result = _ERROR_RESULTS.get(type(error), RESULT_INCONCLUSIVE)
        run.outcome.notes.append("%s: %s" % (error.code, error.message))

    if run.outcome.result == RESULT_PASSED:
        run.outcome.checks.extend(run.evaluate())
        statuses = {check["status"] for check in run.outcome.checks} - {"observed"}
        if "failed" in statuses:
            run.outcome.result = RESULT_FAILED
        elif "inconclusive" in statuses:
            run.outcome.result = RESULT_INCONCLUSIVE
    else:
        run.outcome.checks.extend(run.evaluate())

    cleanup_failed = False
    for step in definition.get("cleanup", []):
        try:
            run.execute(step)
        except HilError as error:
            cleanup_failed = True
            run.outcome.notes.append("cleanup %s: %s: %s"
                                     % (step["action"], error.code, error.message))
    if cleanup_failed and run.outcome.result == RESULT_PASSED:
        run.outcome.result = RESULT_INCONCLUSIVE
        run.outcome.notes.append("cleanup failed; the run is not citable")

    if not _has_any_check(run.outcome.checks) and not run.outcome.notes:
        run.outcome.notes.append("definition asserted nothing")
        run.outcome.result = RESULT_INCONCLUSIVE
    return run.outcome


def _has_any_check(checks: List[Dict[str, Any]]) -> bool:
    return any(check.get("status") != "observed" for check in checks)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    directory = argv[0] if argv else DEFAULT_DIR
    try:
        definitions = load_definitions(directory)
    except (TestDefinitionError, json.JSONDecodeError, OSError) as error:
        print("invalid test definitions: %s" % error, file=sys.stderr)
        return 1
    print("all test definitions valid (%d): %s"
          % (len(definitions), ", ".join(item["id"] for item in definitions)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
