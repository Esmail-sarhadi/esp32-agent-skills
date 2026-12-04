"""End-to-end tests for the local controller API.

Every test talks to a real HTTP server on 127.0.0.1 through urllib, because
the transport, the auth check and the envelope are part of the contract: a
controller that answers correctly in-process but leaks a missing token over
HTTP is not a passing implementation.
"""

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hil import schema as hschema  # noqa: E402
from hil.api.server import create_server  # noqa: E402
from hil.boards import load_profile  # noqa: E402
from hil.controllers.base import CAPABILITIES, Measurement  # noqa: E402
from hil.controllers.mock import MockController  # noqa: E402

TOKEN = "test-token-123"

PROFILE = load_profile(str(ROOT / "boards" / "mock-devkit.json"))


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        # The audit line is written after the response leaves the socket, so a
        # handler thread can still touch the directory while it is deleted;
        # that race is test-teardown noise, not a server defect.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.audit_path = os.path.join(self.tmp.name, "audit.jsonl")
        fixtures = {"temp": Measurement(sensor_id="temp", unit="temperature_c",
                                        value=23.4)}
        self.controller = MockController(PROFILE, fixtures=fixtures)
        self.evidence_dir = os.path.join(self.tmp.name, "evidence")
        self.server = create_server(self.controller, PROFILE, TOKEN,
                                    port=0, audit_path=self.audit_path,
                                    evidence_dir=self.evidence_dir)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def call(self, method, path, body=None, raw=None, token=TOKEN):
        headers = {}
        data = None
        if raw is not None:
            data = raw.encode("utf-8") if isinstance(raw, str) else raw
            headers["Content-Type"] = "application/json"
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        request = urllib.request.Request(self.base + path, data=data,
                                         headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            payload = error.read().decode("utf-8")
            return error.code, json.loads(payload) if payload else {}

    def power_on(self):
        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": 60000})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["state"], "on")

    def assert_error(self, status, payload, expected_status, expected_code):
        self.assertEqual(status, expected_status, payload)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["api_version"], "v1")
        self.assertEqual(payload["error"]["code"], expected_code)
        self.assertIn("request_id", payload)


class AuthTests(ApiTestCase):
    def test_missing_token_is_401(self):
        status, payload = self.call("GET", "/api/v1/health", token=None)
        self.assert_error(status, payload, 401, "UNAUTHORIZED")

    def test_wrong_token_is_401(self):
        status, payload = self.call("GET", "/api/v1/health", token="wrong-token")
        self.assert_error(status, payload, 401, "UNAUTHORIZED")

    def test_token_required_on_every_route_including_post(self):
        status, payload = self.call("POST", "/api/v1/estop", raw="", token=None)
        self.assert_error(status, payload, 401, "UNAUTHORIZED")
        self.assertFalse(self.controller.estop_engaged)


class DiscoveryTests(ApiTestCase):
    def test_health_reports_simulation_honestly(self):
        status, payload = self.call("GET", "/api/v1/health")
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["api_version"], "v1")
        self.assertEqual(len(payload["request_id"]), 12)
        data = payload["data"]
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["controller"], "mock-1")
        self.assertTrue(data["simulated"])

    def test_capabilities_match_the_controller(self):
        status, payload = self.call("GET", "/api/v1/capabilities")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["capabilities"], sorted(CAPABILITIES))
        self.assertTrue(payload["data"]["simulated"])

    def test_boards_reflect_the_profile(self):
        status, payload = self.call("GET", "/api/v1/boards")
        self.assertEqual(status, 200, payload)
        boards = payload["data"]
        self.assertEqual(len(boards), 1)
        self.assertEqual(boards[0]["id"], "mock-devkit")
        self.assertEqual(boards[0]["profile_version"], "1.0.0")
        self.assertEqual(boards[0]["verification"], "unverified")

        status, payload = self.call("GET", "/api/v1/boards/mock-devkit")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["soc"], "esp32s3")

    def test_unknown_board_is_404(self):
        status, payload = self.call("GET", "/api/v1/boards/other-board")
        self.assert_error(status, payload, 404, "NOT_FOUND")

    def test_unknown_endpoint_is_404(self):
        status, payload = self.call("GET", "/api/v1/nope")
        self.assert_error(status, payload, 404, "NOT_FOUND")


class PowerTests(ApiTestCase):
    def test_power_is_off_by_default(self):
        status, payload = self.call("POST", "/api/v1/gpio/read", {"pin": 48})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")

    def test_enable_requires_a_bounded_duration(self):
        status, payload = self.call("POST", "/api/v1/power/enable", {})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": 0})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": 600001})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": True})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": 1000, "extend": True})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

    def test_enable_and_disable(self):
        self.power_on()
        status, payload = self.call("POST", "/api/v1/power/disable")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["state"], "off")
        self.assertEqual(self.controller.power_state(), "off")


class GpioTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.power_on()

    def test_write_then_read_roundtrip(self):
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 48, "value": 1})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"], {"pin": 48, "value": 1})

        status, payload = self.call("POST", "/api/v1/gpio/read", {"pin": 48})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"], {"pin": 48, "value": 1})

    def test_input_pin_cannot_be_driven(self):
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 8, "value": 1})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")

    def test_undeclared_and_reserved_pins_are_blocked(self):
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 6, "value": 1})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")
        status, payload = self.call("POST", "/api/v1/gpio/read", {"pin": 0})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")

    def test_pin_out_of_range_is_a_request_error(self):
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 70, "value": 1})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

    def test_value_must_be_zero_or_one(self):
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 48, "value": 2})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")
        status, payload = self.call("POST", "/api/v1/gpio/write", {"pin": 48, "value": True})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")


class MeasurementTests(ApiTestCase):
    def test_measurements_need_power(self):
        status, payload = self.call("GET", "/api/v1/measurements")
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")

    def test_fixtures_answer_and_missing_sensors_are_listed(self):
        self.power_on()
        status, payload = self.call("GET", "/api/v1/measurements")
        self.assertEqual(status, 200, payload)
        self.assertEqual(len(payload["data"]["measurements"]), 1)
        measurement = payload["data"]["measurements"][0]
        self.assertEqual(measurement["sensor_id"], "temp")
        self.assertEqual(measurement["value"], 23.4)
        self.assertEqual(measurement["validity"], "valid")
        self.assertEqual(payload["data"]["unavailable_sensors"], ["hum"])


class SerialAndResetTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.power_on()

    def test_reset_emits_the_banner_into_the_log(self):
        status, payload = self.call("POST", "/api/v1/reset", {"method": "hard"})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["result"], "reset:hard")

        status, payload = self.call("GET", "/api/v1/serial/logs")
        self.assertEqual(status, 200, payload)
        lines = payload["data"]["lines"]
        self.assertTrue(any("app: ready" in line for line in lines), lines)
        self.assertIsInstance(payload["data"]["next_index"], int)

    def test_unknown_reset_method_is_a_request_error(self):
        status, payload = self.call("POST", "/api/v1/reset", {"method": "soft"})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

    def test_non_integer_since_is_a_request_error(self):
        status, payload = self.call("GET", "/api/v1/serial/logs?since=abc")
        self.assert_error(status, payload, 400, "INVALID_REQUEST")


class EstopTests(ApiTestCase):
    def test_estop_trips_over_http_and_is_sticky(self):
        self.power_on()
        status, payload = self.call("POST", "/api/v1/estop", raw="")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["result"], "estop")

        status, payload = self.call("GET", "/api/v1/health")
        self.assertEqual(payload["data"]["status"], "degraded")

        status, payload = self.call("POST", "/api/v1/power/enable",
                                    {"max_duration_ms": 1000})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")

        status, payload = self.call("POST", "/api/v1/gpio/read", {"pin": 48})
        self.assert_error(status, payload, 403, "SAFETY_BLOCKED")


class JobEndpointTests(ApiTestCase):
    def create_job(self, **overrides):
        body = {
            "board_id": "mock-devkit",
            "test_ids": ["boot-banner"],
            "approve_build": True,
            "approve_flash": True,
        }
        body.update(overrides)
        return self.call("POST", "/api/v1/jobs", body)

    def assert_valid_job_view(self, job):
        schema = json.loads(
            (ROOT / "schemas" / "hil-api.schema.json").read_text(encoding="utf-8"))
        errors = hschema.validate(
            job, {"$defs": schema["$defs"], "$ref": "#/$defs/job_view"})
        self.assertEqual(errors, [], job)

    def test_pre_approved_job_reaches_passed_over_http(self):
        status, payload = self.create_job()
        self.assertEqual(status, 200, payload)
        job = payload["data"]
        self.assertEqual(job["state"], "PASSED")
        self.assert_valid_job_view(job)
        states = [entry["state"] for entry in job["history"]]
        self.assertEqual(states[0], "CREATED")
        self.assertEqual(states[-2:], ["EVALUATING", "PASSED"])

    def test_default_request_parks_and_resumes_through_the_gates(self):
        status, payload = self.create_job(approve_build=False, approve_flash=False)
        self.assertEqual(status, 200, payload)
        job = payload["data"]
        self.assertEqual(job["state"], "AWAITING_APPROVAL")
        job_id = job["job_id"]

        status, payload = self.call("GET", "/api/v1/jobs/" + job_id)
        self.assertEqual(payload["data"]["state"], "AWAITING_APPROVAL")

        status, payload = self.call("POST", "/api/v1/jobs/%s/approve" % job_id,
                                    {"gate": "build"})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["state"], "AWAITING_FLASH_APPROVAL")

        status, payload = self.call("POST", "/api/v1/jobs/%s/approve" % job_id,
                                    {"gate": "flash"})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["state"], "PASSED")

    def test_approving_the_wrong_gate_is_a_conflict(self):
        status, payload = self.create_job(approve_build=False)
        job_id = payload["data"]["job_id"]
        status, payload = self.call("POST", "/api/v1/jobs/%s/approve" % job_id,
                                    {"gate": "flash"})
        self.assert_error(status, payload, 409, "CONFLICT")

    def test_cancel_stops_a_parked_job(self):
        status, payload = self.create_job(approve_build=False)
        job_id = payload["data"]["job_id"]
        status, payload = self.call("POST", "/api/v1/jobs/%s/cancel" % job_id,
                                    raw="")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["state"], "CANCELLED")
        status, payload = self.call("POST", "/api/v1/jobs/%s/approve" % job_id,
                                    {"gate": "build"})
        self.assert_error(status, payload, 409, "CONFLICT")

    def test_invalid_job_body_is_a_request_error(self):
        status, payload = self.create_job(test_ids=[])
        self.assert_error(status, payload, 400, "INVALID_REQUEST")
        status, payload = self.call("POST", "/api/v1/jobs",
                                    {"board_id": "mock-devkit",
                                     "test_ids": ["boot-banner"]})
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

    def test_unknown_job_is_not_found(self):
        status, payload = self.call("GET", "/api/v1/jobs/0123456789abcdef")
        self.assert_error(status, payload, 404, "NOT_FOUND")

    def test_results_return_the_written_evidence(self):
        status, payload = self.create_job()
        job_id = payload["data"]["job_id"]
        status, payload = self.call("GET", "/api/v1/jobs/%s/results" % job_id)
        self.assertEqual(status, 200, payload)
        data = payload["data"]
        schema = json.loads(
            (ROOT / "schemas" / "hil-api.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(
            hschema.validate(data, {"$defs": schema["$defs"],
                                    "$ref": "#/$defs/job_results"}), [])
        self.assertEqual(data["result"], "PASSED")
        self.assertTrue(os.path.isdir(data["evidence_path"]))
        record_path = os.path.join(data["evidence_path"], "records",
                                   "boot-banner.json")
        self.assertTrue(os.path.isfile(record_path))
        report = (Path(data["evidence_path"]) / "report.md").read_text(
            encoding="utf-8")
        self.assertIn("not performed", report)

    def test_results_for_a_parked_job_are_a_conflict(self):
        status, payload = self.create_job(approve_build=False)
        job_id = payload["data"]["job_id"]
        status, payload = self.call("GET", "/api/v1/jobs/%s/results" % job_id)
        self.assert_error(status, payload, 409, "CONFLICT")

    def test_results_for_a_cancelled_job_are_a_conflict(self):
        status, payload = self.create_job(approve_build=False)
        job_id = payload["data"]["job_id"]
        self.call("POST", "/api/v1/jobs/%s/cancel" % job_id, raw="")
        status, payload = self.call("GET", "/api/v1/jobs/%s/results" % job_id)
        self.assert_error(status, payload, 409, "CONFLICT")


class TransportTests(ApiTestCase):
    def test_invalid_json_is_a_request_error(self):
        status, payload = self.call("POST", "/api/v1/power/enable", raw="not json")
        self.assert_error(status, payload, 400, "INVALID_REQUEST")

    def test_missing_content_length_is_a_request_error(self):
        host, port = "127.0.0.1", self.server.server_address[1]
        with socket.create_connection((host, port), timeout=5) as sock:
            request = (
                "POST /api/v1/estop HTTP/1.1\r\n"
                "Host: %s:%d\r\n"
                "Authorization: Bearer %s\r\n\r\n" % (host, port, TOKEN)
            )
            sock.sendall(request.encode("ascii"))
            sock.settimeout(5)
            chunks = []
            while True:
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    break
                if not chunk:
                    break
                chunks.append(chunk)
        raw = b"".join(chunks).decode("utf-8", "replace")
        self.assertIn("400", raw.split("\r\n", 1)[0])
        self.assertIn('"code": "INVALID_REQUEST"', raw)
        self.assertFalse(self.controller.estop_engaged)

    def test_client_disconnect_does_not_kill_the_server(self):
        host, port = "127.0.0.1", self.server.server_address[1]
        body = b'{"pin": 48}'
        request = (
            "POST /api/v1/gpio/read HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "Authorization: Bearer %s\r\n"
            "Content-Type: application/json\r\n"
            "Content-Length: %d\r\n\r\n" % (host, port, TOKEN, len(body))
        )
        with socket.create_connection((host, port), timeout=5) as sock:
            sock.sendall(request.encode("ascii") + body)
        # closed without reading the response; the server must keep serving
        status, payload = self.call("GET", "/api/v1/health")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["data"]["status"], "ok")

    def test_concurrent_clients_are_serialized_safely(self):
        def fetch(_index):
            return self.call("GET", "/api/v1/health")[0]

        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(fetch, range(40)))
        self.assertEqual(statuses, [200] * 40)


class ServerGuardTests(unittest.TestCase):
    def test_create_server_refuses_remote_binds(self):
        controller = MockController(PROFILE)
        with self.assertRaises(ValueError):
            create_server(controller, PROFILE, TOKEN, host="0.0.0.0", port=0)

    def test_create_server_refuses_to_run_without_a_token(self):
        controller = MockController(PROFILE)
        with self.assertRaises(ValueError):
            create_server(controller, PROFILE, "", port=0)


class AuditTests(ApiTestCase):
    def wait_for_records(self, count, timeout=5.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            records = self.server.context.audit.read()
            if len(records) >= count:
                return records
            time.sleep(0.01)
        return self.server.context.audit.read()

    def test_exactly_one_record_per_request(self):
        self.call("GET", "/api/v1/health")
        self.call("GET", "/api/v1/health", token="wrong")
        records = self.wait_for_records(2)
        self.assertEqual(len(records), 2)
        for record in records:
            self.assertIn("at", record)
            self.assertIn("request_id", record)
            self.assertIn("method", record)
            self.assertIn("path", record)
            self.assertIn("outcome", record)
        self.assertEqual(records[0]["outcome"], "ok")
        self.assertEqual(records[1]["outcome"], "error")
        self.assertEqual(records[1]["code"], "UNAUTHORIZED")

    def test_secrets_are_redacted_in_the_log(self):
        self.server.context.audit.record({
            "token": "super-secret",
            "nested": {"authorization": "Bearer abc", "password": "hunter2"},
            "note": "kept",
        })
        with open(self.audit_path, "r", encoding="utf-8") as handle:
            text = handle.read()
        for secret in ("super-secret", "Bearer abc", "hunter2"):
            self.assertNotIn(secret, text)
        self.assertIn("[redacted]", text)
        self.assertIn("kept", text)


if __name__ == "__main__":
    unittest.main()
