import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools", "pincheck.py")


def run(*args):
    return subprocess.run(
        [sys.executable, TOOL, *args],
        capture_output=True,
        text=True,
        check=False,
    )


class PinCheckTest(unittest.TestCase):
    def test_flash_pin_is_an_error(self):
        result = run("--soc", "esp32", "--assign", "6=led")
        self.assertEqual(result.returncode, 1)
        self.assertIn("SPI flash", result.stdout)

    def test_safe_pin_exits_zero(self):
        result = run("--soc", "esp32", "--assign", "32=led")
        self.assertEqual(result.returncode, 0)
        self.assertIn("no constraint found", result.stdout)

    def test_input_only_pin_warns(self):
        result = run("--soc", "esp32", "--assign", "34=button")
        self.assertEqual(result.returncode, 0)
        self.assertIn("input-only", result.stdout)

    def test_strapping_pin_warns(self):
        result = run("--soc", "esp32", "--assign", "12=relay")
        self.assertIn("strapping pin", result.stdout)

    def test_duplicate_pin_is_an_error(self):
        result = run("--soc", "esp32", "--assign", "25=a,25=b")
        self.assertEqual(result.returncode, 1)
        self.assertIn("assigned twice", result.stdout)

    def test_pin_out_of_range_is_an_error(self):
        result = run("--soc", "esp32c3", "--assign", "40=led")
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not exist", result.stdout)

    def test_json_output(self):
        result = run("--soc", "esp32", "--assign", "6=led", "--json")
        data = json.loads(result.stdout)
        self.assertEqual(data["errors"], 1)
        self.assertEqual(data["pins"][0]["pin"], 6)

    def test_unknown_soc_is_rejected(self):
        result = run("--soc", "esp8266", "--assign", "4=led")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown SoC", result.stderr)

    def test_file_input(self):
        path = os.path.join(ROOT, "examples", "pinmap.txt")
        result = run("--soc", "esp32", "--file", path)
        self.assertEqual(result.returncode, 1)
        self.assertIn("status_led", result.stdout)


class PinDatabaseTests(unittest.TestCase):
    """The database is the source of truth, so its shape is under test too."""

    def setUp(self):
        with open(os.path.join(ROOT, "data", "esp32-pins.json"), encoding="utf-8") as handle:
            self.db = json.load(handle)

    def test_every_soc_names_its_source(self):
        for key, soc in self.db["socs"].items():
            self.assertIn("sources", soc, "%s has no sources block" % key)
            self.assertTrue(soc["sources"].get("datasheet"), "%s names no datasheet" % key)
            self.assertTrue(soc["sources"].get("url", "").startswith("https://"),
                            "%s source url is not https" % key)

    def test_every_soc_has_the_keys_pincheck_reads(self):
        for key in ("esp32", "esp32s2", "esp32s3", "esp32c3", "esp32c6", "esp32h2", "esp32p4"):
            self.assertIn(key, self.db["socs"])
            soc = self.db["socs"][key]
            for field in ("label", "valid_range", "reserved_flash", "input_only", "uart0",
                          "adc2_blocked_by_wifi", "strapping", "notes"):
                self.assertIn(field, soc, "%s is missing %s" % (key, field))

    def test_pin_lists_stay_inside_the_valid_range(self):
        for key, soc in self.db["socs"].items():
            low, high = soc["valid_range"]
            lists = ["reserved_flash", "input_only", "uart0", "adc2_blocked_by_wifi",
                     "usb", "jtag", "psram_reserved"]
            pins = [p for name in lists for p in soc.get(name, [])]
            pins += [int(p) for p in soc["strapping"]]
            for pin in pins:
                self.assertTrue(low <= pin <= high,
                                "%s lists GPIO%d outside %d-%d" % (key, pin, low, high))

    def test_missing_ranges_are_inside_the_valid_range(self):
        for key, soc in self.db["socs"].items():
            low, high = soc["valid_range"]
            for name, (start, stop) in soc.get("missing_ranges", {}).items():
                self.assertTrue(low <= start <= stop <= high, "%s has a bad missing range %s" % (key, name))


class NewSocPincheckTests(unittest.TestCase):
    def test_c6_flash_pin_is_an_error(self):
        result = run("--soc", "esp32c6", "--assign", "30=led")
        self.assertEqual(result.returncode, 1)
        self.assertIn("SPI flash", result.stdout)

    def test_c6_uart0_is_a_note(self):
        result = run("--soc", "esp32c6", "--assign", "16=tx")
        self.assertEqual(result.returncode, 0)
        self.assertIn("UART0", result.stdout)

    def test_c6_strapping_pin_warns(self):
        result = run("--soc", "esp32c6", "--assign", "9=btn")
        self.assertEqual(result.returncode, 0)
        self.assertIn("strapping pin", result.stdout)

    def test_h2_gap_is_an_error(self):
        result = run("--soc", "esp32h2", "--assign", "18=led")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not led out", result.stdout)

    def test_h2_has_no_flash_collision(self):
        result = run("--soc", "esp32h2", "--assign", "27=dplus", "--json")
        self.assertEqual(json.loads(result.stdout)["errors"], 0)
        self.assertIn("USB", result.stdout)

    def test_s2_input_only_pin_warns(self):
        result = run("--soc", "esp32s2", "--assign", "46=btn")
        self.assertEqual(result.returncode, 0)
        self.assertIn("input-only", result.stdout)

    def test_s2_flash_pin_is_an_error(self):
        result = run("--soc", "esp32s2", "--assign", "26=cs")
        self.assertEqual(result.returncode, 1)
        self.assertIn("SPI flash", result.stdout)

    def test_p4_psram_line_warns(self):
        result = run("--soc", "esp32p4", "--assign", "43=clk")
        self.assertEqual(result.returncode, 0)
        self.assertIn("PSRAM", result.stdout)

    def test_p4_jtag_pin_is_a_note(self):
        result = run("--soc", "esp32p4", "--assign", "4=mtms")
        self.assertEqual(result.returncode, 0)
        self.assertIn("JTAG", result.stdout)


if __name__ == "__main__":
    unittest.main()
