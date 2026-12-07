"""Tests for the remote bench-agent adapters.

Each test runs a fake agent on a loopback socket, because the wire protocol
is part of the adapter contract: request shape, closed op set, id pairing,
error mapping and timeouts. No real hardware is touched; the adapters are
implemented but explicitly unverified.
"""

import json
import socket
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import CAPABILITIES, Controller, Measurement  # noqa: E402
from hil.controllers.esp32_controller import Esp32Controller  # noqa: E402
from hil.controllers.raspberry_pi import RaspberryPiController  # noqa: E402
from hil.controllers.remote import RemoteController  # noqa: E402
from hil.errors import (  # noqa: E402
    ControllerFault,
    InvalidRequest,
    NotFound,
    SafetyBlocked,
    Timeout,
)

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))

_DEFAULT_DATA = {
    "info": {"id": "pi-bench-01", "adapter_version": "protocol-1"},
    "health": {"status": "ok", "uptime_s": 12.5},
    "capabilities": list(CAPABILITIES),
    "power_enable": "on",
    "power_disable": "off",
    "power_state": "off",
    "gpio_read": 1,
    "gpio_write": 0,
    "adc_read": 1.25,
    "reset": "hard",
    "serial_logs": {"lines": ["I boot"], "next_index": 1},
    "measure": {"sensor_id": "temp", "unit": "temperature_c",
                "value": 21.5, "validity": "valid"},
    "stimulate": "applied",
    "emergency_stop": "estop",
}


class FakeAgent:
    def __init__(self, respond=None, answer=True):
        self.requests = []
        self._respond = respond or self._default_response
        self._answer = answer
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind(("127.0.0.1", 0))
        self._socket.listen(8)
        self.port = self._socket.getsockname()[1]
        self._closed = False
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _default_response(self, request):
        data = _DEFAULT_DATA[request["op"]]
        return {"id": request["id"], "ok": True, "data": data}

    def _serve(self):
        while not self._closed:
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            with connection:
                reader = connection.makefile("rb")
                line = reader.readline(65536)
                if not line:
                    continue
                request = json.loads(line.decode("utf-8"))
                self.requests.append(request)
                if not self._answer:
                    time.sleep(1.0)
                    continue
                response = self._respond(request)
                connection.sendall(
                    (json.dumps(response) + "\n").encode("utf-8"))

    def close(self):
        self._closed = True
        self._socket.close()


class RemoteTestCase(unittest.TestCase):
    def setUp(self):
        self.agent = FakeAgent()
        self.addCleanup(self.agent.close)

    def make_adapter(self, cls=RaspberryPiController, **kwargs):
        kwargs.setdefault("timeout_s", 2.0)
        return cls(PROFILE, port=self.agent.port, **kwargs)


class IdentityTests(RemoteTestCase):
    def test_adapter_kinds_and_unverified_validation(self):
        self.assertEqual(RaspberryPiController.kind, "raspberry_pi")
        self.assertEqual(Esp32Controller.kind, "esp32")
        self.assertEqual(RaspberryPiController.validation, "unverified")
        self.assertEqual(Esp32Controller.validation, "unverified")
        self.assertTrue(issubclass(RaspberryPiController, Controller))
        self.assertTrue(issubclass(Esp32Controller, RemoteController))

    def test_info_is_never_simulated(self):
        adapter = self.make_adapter()
        info = adapter.info()
        self.assertEqual(info.kind, "raspberry_pi")
        self.assertFalse(info.simulated)
        self.assertEqual(info.adapter_version, "protocol-1")
        self.assertEqual(self.agent.requests[0]["op"], "info")

    def test_simulated_agent_claim_is_refused(self):
        def respond(request):
            return {"id": request["id"], "ok": True,
                    "data": {"id": "x", "simulated": True}}
        self.agent._respond = respond
        with self.assertRaises(ControllerFault):
            self.make_adapter().info()

    def test_capabilities_stay_in_the_shared_vocabulary(self):
        adapter = self.make_adapter()
        self.assertEqual(adapter.capabilities(), set(CAPABILITIES))
        self.agent._respond = lambda request: {
            "id": request["id"], "ok": True, "data": ["power", "teleport"]}
        with self.assertRaises(ControllerFault):
            adapter.capabilities()


class LocalValidationTests(RemoteTestCase):
    def test_power_bounds_are_enforced_before_any_request(self):
        adapter = self.make_adapter()
        for bad in (0, -5, 600001):
            with self.assertRaises(SafetyBlocked):
                adapter.power_enable(bad)
        self.assertEqual(self.agent.requests, [])
        self.assertEqual(adapter.power_enable(5000), "on")
        self.assertEqual(self.agent.requests[0]["params"],
                         {"max_duration_ms": 5000})

    def test_gpio_is_validated_against_the_profile_before_any_request(self):
        adapter = self.make_adapter()
        with self.assertRaises(SafetyBlocked):
            adapter.gpio_write(0, 1)  # reserved pin
        with self.assertRaises(SafetyBlocked):
            adapter.gpio_write(8, 1)  # declared input, unsafe to drive
        with self.assertRaises(SafetyBlocked):
            adapter.adc_read(4)  # not an ADC pin
        self.assertEqual(self.agent.requests, [])
        self.assertEqual(adapter.gpio_write(48, 1), 0)
        self.assertEqual(self.agent.requests[0]["op"], "gpio_write")

    def test_reset_methods_are_closed(self):
        adapter = self.make_adapter()
        with self.assertRaises(InvalidRequest):
            adapter.reset("wiggle")
        self.assertEqual(self.agent.requests, [])
        self.assertEqual(adapter.reset("bootloader"), "hard")

    def test_stimulus_duration_is_bounded(self):
        adapter = self.make_adapter()
        with self.assertRaises(SafetyBlocked):
            adapter.stimulate("gpio_level", {"pin": 4, "value": 1}, -1)
        with self.assertRaises(SafetyBlocked):
            adapter.stimulate("gpio_level", {"pin": 4, "value": 1}, 600001)
        self.assertEqual(self.agent.requests, [])
        self.assertEqual(adapter.stimulate("gpio_level",
                                           {"pin": 4, "value": 1}, 50),
                         "applied")


class WireProtocolTests(RemoteTestCase):
    def test_power_and_gpio_requests_carry_the_operation(self):
        adapter = self.make_adapter()
        self.assertEqual(adapter.power_state(), "off")
        self.assertEqual(adapter.gpio_read(4), 1)
        self.assertEqual(
            [(r["op"], r["params"]) for r in self.agent.requests],
            [("power_state", {}), ("gpio_read", {"pin": 4})])

    def test_measurement_is_parsed_into_the_shared_type(self):
        adapter = self.make_adapter()
        reading = adapter.measure("temp")
        self.assertIsInstance(reading, Measurement)
        self.assertEqual(reading.sensor_id, "temp")
        self.assertEqual(reading.unit, "temperature_c")
        self.assertAlmostEqual(reading.value, 21.5)
        self.assertEqual(reading.validity, "valid")

    def test_serial_logs_are_parsed(self):
        adapter = self.make_adapter()
        lines, next_index = adapter.serial_logs(3, 50)
        self.assertEqual(lines, ["I boot"])
        self.assertEqual(next_index, 1)
        self.assertEqual(self.agent.requests[0]["params"],
                         {"since": 3, "limit": 50})

    def test_token_is_sent_when_configured(self):
        adapter = self.make_adapter(token="bench-t0ken")
        adapter.power_state()
        self.assertEqual(self.agent.requests[0]["token"], "bench-t0ken")

    def test_wrong_request_id_is_refused(self):
        self.agent._respond = lambda request: {
            "id": request["id"] + 1, "ok": True, "data": "off"}
        with self.assertRaises(ControllerFault):
            self.make_adapter().power_state()


class FailureModeTests(unittest.TestCase):
    def test_remote_error_codes_map_to_exception_classes(self):
        agent = FakeAgent(respond=lambda request: {
            "id": request["id"], "ok": False,
            "error": {"code": "SAFETY_BLOCKED", "message": "interlock open"}})
        self.addCleanup(agent.close)
        adapter = RaspberryPiController(PROFILE, port=agent.port, timeout_s=2.0)
        with self.assertRaises(SafetyBlocked):
            adapter.power_state()

        agent._respond = lambda request: {
            "id": request["id"], "ok": False,
            "error": {"code": "NOT_FOUND", "message": "no such sensor"}}
        with self.assertRaises(NotFound):
            adapter.measure("missing")

        agent._respond = lambda request: {
            "id": request["id"], "ok": False,
            "error": {"code": "TEAPOT", "message": "unexpected"}}
        with self.assertRaises(ControllerFault):
            adapter.power_state()

    def test_silent_agent_times_out(self):
        agent = FakeAgent(answer=False)
        self.addCleanup(agent.close)
        adapter = RaspberryPiController(PROFILE, port=agent.port, timeout_s=0.2)
        with self.assertRaises(Timeout):
            adapter.power_state()

    def test_unreachable_agent_is_a_controller_fault(self):
        # The .invalid TLD never resolves (RFC 2606), so this exercises the
        # unreachable-host path deterministically; a closed loopback port can
        # surface as either connection-refused or connect-timeout per OS.
        adapter = RaspberryPiController(PROFILE, host="bench-agent.invalid",
                                        port=8700, timeout_s=0.5)
        with self.assertRaises(ControllerFault):
            adapter.power_state()

    def test_non_object_response_is_refused(self):
        # A responder returning None serializes to the JSON line "null",
        # which the client rejects as not-an-object.
        agent = FakeAgent(respond=lambda request: None)
        self.addCleanup(agent.close)
        adapter = RaspberryPiController(PROFILE, port=agent.port, timeout_s=1.0)
        with self.assertRaises(ControllerFault):
            adapter.power_state()


if __name__ == "__main__":
    unittest.main()
