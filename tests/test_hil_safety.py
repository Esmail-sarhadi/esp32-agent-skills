"""Safety contract pins.

Behavioral safety tests live with their subjects (policy and estop in
`test_hil_mock`, transport and redaction in `test_hil_api`, adaptation
refusals in `test_hil_remote_controllers`). This file pins the structural
promises those tests rely on: the action vocabulary is closed, observations
are a closed set, no API request model can express a shell command, a file
path or a URL, and a tripped emergency stop blocks the whole job pipeline.
"""

import inspect
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import engine  # noqa: E402
from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402
from hil.controllers.remote import RemoteController  # noqa: E402
from hil.orchestrator import Orchestrator  # noqa: E402

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))
API_SCHEMA = json.loads(
    (ROOT / "schemas" / "hil-api.schema.json").read_text(encoding="utf-8"))

FORBIDDEN_REQUEST_KEYS = {"command", "cmd", "shell", "script", "exec",
                          "file", "filename", "path", "url", "uri"}


class ClosedVocabularyTests(unittest.TestCase):
    def test_engine_action_vocabulary_is_exactly_these_actions(self):
        self.assertEqual(set(engine._STEP_ACTIONS), {
            "power.enable", "power.disable", "reset", "gpio.write", "delay",
            "stimulus.gpio_level", "stimulus.adc_voltage",
            "stimulus.serial_inject",
        })

    def test_observation_sources_are_a_closed_set(self):
        self.assertEqual(set(engine._OBSERVATIONS),
                         {"serial", "gpio", "adc", "sensor", "controller"})

    def test_api_request_models_cannot_express_shell_paths_or_urls(self):
        request_models = [name for name in API_SCHEMA["$defs"]
                          if name.endswith("_request")]
        self.assertTrue(request_models)
        for name in request_models:
            properties = API_SCHEMA["$defs"][name].get("properties", {})
            leaked = set(properties) & FORBIDDEN_REQUEST_KEYS
            self.assertEqual(leaked, set(),
                             "%s exposes %s" % (name, sorted(leaked)))

    def test_remote_adapter_covers_the_whole_controller_interface(self):
        abstract = {
            name for name, member in inspect.getmembers(
                RemoteController, predicate=inspect.isfunction)
            if getattr(member, "__isabstractmethod__", False)
        }
        self.assertEqual(abstract, set())


class EstopPipelineTests(unittest.TestCase):
    def test_tripped_estop_blocks_a_whole_job(self):
        controller = MockController(
            PROFILE,
            fixtures={"temp": Measurement(sensor_id="temp",
                                          unit="temperature_c", value=23.4)})
        controller.emergency_stop()
        orchestrator = Orchestrator(controller, PROFILE)
        job = orchestrator.create_job({
            "board_id": "mock-devkit",
            "test_ids": ["boot-banner", "gpio-led-roundtrip"],
            "approve_build": True,
            "approve_flash": True,
        })
        orchestrator.run(job.id)
        self.assertEqual(job.state, "BLOCKED")
        self.assertEqual(job.classification, "setup-or-policy")
        self.assertTrue(all(outcome.result == "BLOCKED"
                            for outcome in job.runs[-1]))


if __name__ == "__main__":
    unittest.main()
