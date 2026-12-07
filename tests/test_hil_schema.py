"""Tests for the stdlib JSON Schema validator and the HIL 2.0 schemas."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import schema as hs  # noqa: E402

SCHEMA_DIR = ROOT / "schemas"
HASH = "a" * 64

VALID_BOARD = {
    "schema_version": "1.0",
    "id": "example-devkit",
    "version": "1.0.0",
    "manufacturer": "Example",
    "board_name": "Example DevKit",
    "board_revision": "UNKNOWN",
    "soc": "esp32s3",
    "sources": [
        {"title": "Example module datasheet", "kind": "datasheet",
         "url": "https://example.invalid/datasheet.pdf"}
    ],
    "verification": {"status": "unverified"},
    "gpio_mapping": [
        {"pin": 4, "function": "SDA", "direction": "bidirectional",
         "source": "schematic page 2"}
    ],
}

VALID_TEST_DEFINITION = {
    "schema_version": "1.0",
    "id": "boot-and-startup",
    "version": "1.0.0",
    "description": "Firmware boots, prints its banner and stays up.",
    "category": "boot",
    "requirements": {"capabilities": ["serial"]},
    "timeout_ms": 30000,
    "retries": 1,
    "safety": {"classification": "low", "requires_approval": False},
    "evidence_required": ["serial_logs"],
}

VALID_EVIDENCE = {
    "schema_version": "1.0",
    "job_id": "job-2026-12-04-0001",
    "test_id": "boot-and-startup",
    "board_id": "example-devkit",
    "board_profile_version": "1.0",
    "test_definition_version": "1.0",
    "evidence_level": "simulated",
    "firmware": {"source_hash": HASH},
    "controller": {"id": "mock-1", "kind": "mock"},
    "levels": {
        "static": "passed",
        "host": "passed",
        "build": "passed",
        "flash": "completed",
        "hardware": "not_performed",
    },
    "timestamps": {"created": "2026-12-04T10:00:00Z"},
    "evaluation": {"result": "PASSED", "classification": "none"},
}

VALID_ENVELOPE = {
    "api_version": "v1",
    "ok": True,
    "data": {"status": "ok"},
    "request_id": "req-1",
}


def load(name: str) -> dict:
    return hs.load_and_check(str(SCHEMA_DIR / name))


def validate_model(document: dict, model: str, instance) -> list:
    wrapper = {"$defs": document["$defs"], "$ref": "#/$defs/" + model}
    return hs.validate(instance, wrapper)


class ValidatorBehaviourTests(unittest.TestCase):
    def test_type_mismatch_is_reported(self):
        errors = hs.validate("text", {"type": "integer"})
        self.assertEqual(len(errors), 1)
        self.assertIn("expected integer", errors[0])

    def test_boolean_is_not_a_number(self):
        self.assertTrue(hs.validate(True, {"type": "number"}))
        self.assertTrue(hs.validate(True, {"type": "integer"}))
        self.assertFalse(hs.validate(1, {"type": "integer"}))

    def test_enum_keeps_boolean_and_number_apart(self):
        self.assertTrue(hs.validate(True, {"enum": [0, 1]}))
        self.assertFalse(hs.validate(1, {"enum": [0, 1]}))

    def test_required_and_additional_properties(self):
        schema = {
            "type": "object",
            "required": ["name"],
            "additionalProperties": False,
            "properties": {"name": {"type": "string"}},
        }
        self.assertTrue(hs.validate({}, schema))
        self.assertTrue(hs.validate({"name": "x", "extra": 1}, schema))
        self.assertFalse(hs.validate({"name": "x"}, schema))

    def test_pattern_and_length_bounds(self):
        schema = {"type": "string", "pattern": "^a+$", "minLength": 2, "maxLength": 4}
        self.assertFalse(hs.validate("aaa", schema))
        self.assertTrue(hs.validate("a", schema))
        self.assertTrue(hs.validate("b", schema))
        self.assertTrue(hs.validate("aaaaa", schema))

    def test_numeric_bounds(self):
        schema = {"type": "number", "minimum": 1, "maximum": 3,
                  "exclusiveMinimum": 0, "exclusiveMaximum": 4}
        self.assertFalse(hs.validate(2, schema))
        self.assertTrue(hs.validate(0, schema))
        self.assertTrue(hs.validate(4, schema))

    def test_array_items_and_uniqueness(self):
        schema = {"type": "array", "items": {"type": "integer"},
                  "uniqueItems": True, "minItems": 1}
        self.assertFalse(hs.validate([1, 2], schema))
        self.assertTrue(hs.validate([], schema))
        self.assertTrue(hs.validate([1, 1], schema))
        self.assertTrue(hs.validate(["x"], schema))

    def test_local_ref_resolution(self):
        schema = {
            "$defs": {"port": {"type": "integer", "minimum": 1, "maximum": 65535}},
            "type": "object",
            "properties": {"port": {"$ref": "#/$defs/port"}},
        }
        self.assertFalse(hs.validate({"port": 80}, schema))
        self.assertTrue(hs.validate({"port": 0}, schema))

    def test_one_of_requires_exactly_one_match(self):
        schema = {"oneOf": [{"type": "integer"}, {"type": "number"}]}
        self.assertTrue(hs.validate(1, schema))  # matches both -> invalid
        self.assertTrue(hs.validate("x", schema))  # matches none -> invalid
        self.assertFalse(hs.validate("x", {"oneOf": [{"type": "integer"}, {"type": "string"}]}))

    def test_any_of_and_not(self):
        schema = {"anyOf": [{"type": "string"}, {"type": "null"}]}
        self.assertFalse(hs.validate(None, schema))
        self.assertTrue(hs.validate([], schema))
        self.assertTrue(hs.validate(5, {"not": {"type": "integer"}}))

    def test_unknown_keyword_is_rejected_by_check_schema(self):
        with self.assertRaises(ValueError):
            hs.check_schema({"type": "string", "if": {"const": "x"}})

    def test_ref_cycle_is_stopped(self):
        schema = {"$defs": {"loop": {"$ref": "#/$defs/loop"}}, "$ref": "#/$defs/loop"}
        with self.assertRaises(ValueError):
            hs.validate("x", schema)


class CommittedSchemaTests(unittest.TestCase):
    SCHEMA_FILES = [
        "skill.schema.json",
        "board-profile.schema.json",
        "test-definition.schema.json",
        "evidence-record.schema.json",
        "hil-api.schema.json",
    ]

    def test_every_committed_schema_is_supported(self):
        for name in self.SCHEMA_FILES:
            with self.subTest(schema=name):
                hs.load_and_check(str(SCHEMA_DIR / name))

    def test_valid_board_profile_passes(self):
        self.assertEqual(hs.validate(VALID_BOARD, load("board-profile.schema.json")), [])

    def test_board_profile_rejections(self):
        schema = load("board-profile.schema.json")
        cases = {
            "missing sources": {key: value for key, value in VALID_BOARD.items() if key != "sources"},
            "empty sources": dict(VALID_BOARD, sources=[]),
            "bad soc": dict(VALID_BOARD, soc="esp32s9"),
            "extra property": dict(VALID_BOARD, wiring="guess"),
            "bad pin": dict(VALID_BOARD, gpio_mapping=[{"pin": 99, "function": "X"}]),
            "bad revision type": dict(VALID_BOARD, board_revision=3),
        }
        for label, instance in cases.items():
            with self.subTest(case=label):
                self.assertTrue(hs.validate(instance, schema))

    def test_unknown_values_are_allowed_explicitly(self):
        instance = dict(
            VALID_BOARD,
            board_revision="UNKNOWN",
            flash={"size_mb": "UNKNOWN"},
            psram={"present": "UNKNOWN"},
        )
        self.assertEqual(hs.validate(instance, load("board-profile.schema.json")), [])

    def test_valid_test_definition_passes(self):
        self.assertEqual(
            hs.validate(VALID_TEST_DEFINITION, load("test-definition.schema.json")), []
        )

    def test_test_definition_rejections(self):
        schema = load("test-definition.schema.json")
        cases = {
            "unknown category": dict(VALID_TEST_DEFINITION, category="vibes"),
            "too many retries": dict(VALID_TEST_DEFINITION, retries=6),
            "no capabilities": dict(VALID_TEST_DEFINITION, requirements={"capabilities": []}),
            "no evidence": dict(VALID_TEST_DEFINITION, evidence_required=[]),
            "bad timeout": dict(VALID_TEST_DEFINITION, timeout_ms=0),
        }
        for label, instance in cases.items():
            with self.subTest(case=label):
                self.assertTrue(hs.validate(instance, schema))

    def test_valid_evidence_passes(self):
        self.assertEqual(hs.validate(VALID_EVIDENCE, load("evidence-record.schema.json")), [])

    def test_evidence_rejections(self):
        schema = load("evidence-record.schema.json")
        bad_levels = dict(VALID_EVIDENCE["levels"], hardware="probably_fine")
        cases = {
            "bad hash": dict(VALID_EVIDENCE, firmware={"source_hash": "xyz"}),
            "unknown hardware level": dict(VALID_EVIDENCE, levels=bad_levels),
            "missing flash level": dict(
                VALID_EVIDENCE,
                levels={key: value for key, value in VALID_EVIDENCE["levels"].items()
                        if key != "flash"},
            ),
            "unknown evidence level": dict(VALID_EVIDENCE, evidence_level="vibes"),
        }
        for label, instance in cases.items():
            with self.subTest(case=label):
                self.assertTrue(hs.validate(instance, schema))

    def test_api_envelope_passes_and_models_validate(self):
        document = load("hil-api.schema.json")
        self.assertEqual(hs.validate(VALID_ENVELOPE, document), [])
        error_envelope = {"api_version": "v1", "ok": False,
                          "error": {"code": "INVALID_BOARD", "message": "unknown board"}}
        self.assertEqual(hs.validate(error_envelope, document), [])

        job = {
            "job_id": "job-2026-12-04-0001",
            "state": "PREFLIGHT",
            "history": [{"state": "CREATED", "at": "2026-12-04T10:00:00Z"}],
        }
        self.assertEqual(validate_model(document, "job_view", job), [])

        request = {"board_id": "example-devkit", "test_ids": ["boot-and-startup"],
                   "approve_build": True}
        self.assertEqual(validate_model(document, "job_create_request", request), [])

        self.assertEqual(validate_model(document, "job_approve_request",
                                        {"gate": "build"}), [])
        self.assertTrue(validate_model(document, "job_approve_request",
                                       {"gate": "everything"}))

        power = {"max_duration_ms": 600001}
        self.assertTrue(validate_model(document, "power_enable_request", power))
        self.assertEqual(
            validate_model(document, "power_enable_request", {"max_duration_ms": 5000}), []
        )

        bad_job = dict(job, state="ALMOST_DONE")
        self.assertTrue(validate_model(document, "job_view", bad_job))


if __name__ == "__main__":
    unittest.main()
