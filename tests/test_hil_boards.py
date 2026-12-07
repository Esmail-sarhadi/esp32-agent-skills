"""Tests for the board profile system.

The central promise of the design: adding a board is adding a data file.
No module under hil/ knows any board id, so these tests prove profile
loading for files the code has never seen.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil.boards import (  # noqa: E402
    DEFAULT_DIR,
    BoardProfileError,
    load_all,
    load_profile,
)

PINS_PATH = ROOT / "data" / "esp32-pins.json"


def committed_ids():
    return {profile["id"] for profile in load_all(str(DEFAULT_DIR))}


def mock_profile():
    return copy.deepcopy(load_profile(str(ROOT / "boards" / "mock-devkit.json")))


class CommittedBoardsTests(unittest.TestCase):
    def test_every_committed_profile_validates(self):
        profiles = load_all(str(DEFAULT_DIR))
        self.assertEqual(len(profiles), 8)

    def test_reference_profiles_cover_every_soc_in_the_pin_table(self):
        with open(PINS_PATH, "r", encoding="utf-8") as handle:
            socs = set(json.load(handle)["socs"])
        expected = {"reference-" + soc for soc in socs}
        self.assertTrue(expected <= committed_ids(), committed_ids())

    def test_reference_profiles_declare_nothing_drivable(self):
        # A skeleton profile that quietly maps pins would invite an agent to
        # drive hardware nobody verified; every reference board must stay empty.
        for profile in load_all(str(DEFAULT_DIR)):
            if not profile["id"].startswith("reference-"):
                continue
            with self.subTest(board=profile["id"]):
                self.assertEqual(profile.get("gpio_mapping", []), [])
                self.assertNotIn("pins", profile.get("adc", {}))

    def test_mock_board_is_usable_end_to_end(self):
        profile = mock_profile()
        self.assertEqual(profile["id"], "mock-devkit")
        self.assertEqual([entry["pin"] for entry in profile["gpio_mapping"]],
                         [4, 5, 8, 48])
        self.assertEqual(profile["reserved_pins"], [0])


class SemanticRuleTests(unittest.TestCase):
    def assert_rejected(self, profile, fragment):
        with self.assertRaises(BoardProfileError) as caught:
            from hil.boards import validate_profile
            validate_profile(profile)
        self.assertIn(fragment, str(caught.exception))

    def test_duplicate_pin_is_rejected(self):
        profile = mock_profile()
        profile["gpio_mapping"].append({"pin": 48, "function": "LED_COPY",
                                        "direction": "output"})
        self.assert_rejected(profile, "more than once")

    def test_mapped_and_reserved_overlap_is_rejected(self):
        profile = mock_profile()
        profile["gpio_mapping"].append({"pin": 0, "function": "BOOT",
                                        "direction": "input"})
        self.assert_rejected(profile, "both mapped and reserved")

    def test_reserved_adc_pin_is_rejected(self):
        profile = mock_profile()
        profile["adc"]["pins"].append(0)
        self.assert_rejected(profile, "ADC pin(s) [0] are reserved")

    def test_schema_violation_is_rejected(self):
        profile = mock_profile()
        del profile["sources"]
        self.assert_rejected(profile, "sources")

    def test_unknown_soc_does_not_slip_through_the_enum(self):
        profile = mock_profile()
        profile["soc"] = "esp32xx"
        self.assert_rejected(profile, "esp32xx")


class LoadingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def write_profile(self, name, profile):
        path = os.path.join(self.dir, name + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(profile, handle, indent=2)
            handle.write("\n")
        return path

    def test_a_new_board_is_only_a_new_file(self):
        # The id below exists nowhere in the codebase; if this loads, the
        # "adding a board changes no code" claim holds.
        profile = {
            "schema_version": "1.0",
            "id": "bench-widget-01",
            "version": "0.1.0",
            "manufacturer": "UNKNOWN",
            "board_name": "Bench Widget",
            "board_revision": "UNKNOWN",
            "soc": "UNKNOWN",
            "gpio_mapping": [{"pin": 7, "function": "TRIG", "direction": "output"}],
            "sources": [{"title": "hand-written in a test", "kind": "other"}],
            "verification": {"status": "unverified"},
        }
        self.write_profile("bench-widget-01", profile)
        loaded = load_all(self.dir)
        self.assertEqual([item["id"] for item in loaded], ["bench-widget-01"])
        self.assertEqual(loaded[0]["gpio_mapping"][0]["pin"], 7)

    def test_id_must_match_the_file_name(self):
        path = self.write_profile("wrong-name", mock_profile())
        with self.assertRaises(BoardProfileError) as caught:
            load_profile(path)
        self.assertIn("does not match the file name", str(caught.exception))

    def test_empty_directory_is_an_error(self):
        with self.assertRaises(BoardProfileError):
            load_all(self.dir)

    def test_missing_directory_is_an_error(self):
        with self.assertRaises(BoardProfileError):
            load_all(os.path.join(self.dir, "nope"))


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "hil.boards", *args],
            capture_output=True, text=True, check=False, cwd=str(ROOT),
        )

    def test_committed_boards_validate(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("all board profiles valid (8)", result.stdout)

    def test_broken_profile_fails_the_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "broken.json"), "w", encoding="utf-8") as handle:
                handle.write("{not json")
            result = self.run_cli(tmp)
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid board profiles", result.stderr)


if __name__ == "__main__":
    unittest.main()
