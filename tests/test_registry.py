"""The checker registry is the single source of truth for CLI and build."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"

sys.path.insert(0, str(TOOLS_DIR))
import esp32_skills_cli  # noqa: E402


def load_build_module():
    spec = importlib.util.spec_from_file_location("build_script", ROOT / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RegistryDriftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = load_build_module()

    def test_registry_exposes_fifteen_checkers(self):
        self.assertEqual(len(esp32_skills_cli.TOOLS), 15)

    def test_build_stages_exactly_the_registry_modules(self):
        registry_modules = [
            module.__name__ for module, _description in esp32_skills_cli.TOOLS.values()
        ]
        self.assertEqual(self.build.MODULES, registry_modules + ["esp32_skills_cli"])

    def test_every_staged_module_exists_in_tools(self):
        for name in self.build.MODULES:
            with self.subTest(module=name):
                self.assertTrue((TOOLS_DIR / (name + ".py")).is_file())

    def test_no_duplicate_modules_are_staged(self):
        self.assertEqual(len(self.build.MODULES), len(set(self.build.MODULES)))

    def test_every_command_maps_to_a_registry_entry_with_description(self):
        for command, (module, description) in esp32_skills_cli.TOOLS.items():
            with self.subTest(command=command):
                self.assertTrue(hasattr(module, "main"))
                self.assertTrue(description.strip())


if __name__ == "__main__":
    unittest.main()
