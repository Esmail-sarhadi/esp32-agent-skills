"""Local-only, versioned controller API.

Implements the /api/v1 contract in schemas/hil-api.schema.json. The server
binds to 127.0.0.1 by default, requires a bearer token on every request,
records an audit line per request, validates request bodies against the
schema, and maps controller and safety errors to stable error codes.

It never executes shell commands or file paths from requests. Jobs are
driven synchronously: POST /jobs, /approve and /cancel run the pipeline up
to the next gate or terminal state; /results serves the evidence directory
the orchestrator wrote when the job finished (Phase 6).
"""

from __future__ import annotations

import hmac
import json
import os
import re
import threading
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from hil import schema as hschema
from hil import states as st
from hil.api.audit import AuditLog
from hil.controllers.base import Controller
from hil.errors import (
    Conflict,
    HilError,
    InvalidRequest,
    LimitExceeded,
    NotFound,
    NotImplementedYet,
    Unauthorized,
)
from hil.orchestrator import Orchestrator

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
API_SCHEMA_PATH = os.path.join(ROOT, "schemas", "hil-api.schema.json")
MAX_BODY_BYTES = 1_048_576
MAX_SERIAL_LIMIT = 500

_STATUS_BY_CODE = {
    "INVALID_REQUEST": 400,
    "INVALID_BOARD": 400,
    "INVALID_PIN": 400,
    "INVALID_STATE": 409,
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "CONFLICT": 409,
    "NOT_FOUND": 404,
    "SAFETY_BLOCKED": 403,
    "CONTROLLER_FAULT": 500,
    "TIMEOUT": 504,
    "LIMIT_EXCEEDED": 413,
    "NOT_IMPLEMENTED": 501,
    "INTERNAL": 500,
}

_JOB_ITEM = re.compile(
    r"^/api/v1/jobs/([A-Za-z0-9][A-Za-z0-9._-]{7,63})(/results|/cancel|/approve)?$"
)


@dataclass
class ApiContext:
    controller: Controller
    profile: Dict[str, Any]
    token: str
    audit: AuditLog
    api_schema: Dict[str, Any]
    orchestrator: Orchestrator
    lock: threading.Lock = field(default_factory=threading.Lock)

    def validate_request(self, model: str, body: Any) -> None:
        wrapper = {"$defs": self.api_schema["$defs"], "$ref": "#/$defs/" + model}
        errors = hschema.validate(body, wrapper)
        if errors:
            raise InvalidRequest("; ".join(errors[:5]))

    def board_ref(self) -> Dict[str, Any]:
        return {
            "id": str(self.profile.get("id", "unknown")),
            "profile_version": str(self.profile.get("version", "0.0.0")),
            "soc": str(self.profile.get("soc", "UNKNOWN")),
            "verification": str(
                (self.profile.get("verification") or {}).get("status", "unverified")
            ),
        }


class HilServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: Tuple[str, int], context: ApiContext) -> None:
        super().__init__(address, HilApiHandler)
        self.context = context


class HilApiHandler(BaseHTTPRequestHandler):
    server_version = "esp32-hil/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # The audit log is the record; do not also spray stderr.
        pass

    # -- dispatch -----------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def _dispatch(self, method: str) -> None:
        context: ApiContext = self.server.context
        request_id = uuid.uuid4().hex[:12]
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            self._authenticate(context)
            if method == "GET":
                data = self._handle_get(context, path, parse_qs(parsed.query))
            else:
                body = self._read_json()
                data = self._handle_post(context, path, body)
            self._send(200, {
                "api_version": "v1",
                "ok": True,
                "data": data,
                "request_id": request_id,
            })
            context.audit.record({
                "request_id": request_id,
                "method": method,
                "path": path,
                "outcome": "ok",
            })
        except HilError as error:
            status = _STATUS_BY_CODE.get(error.code, 500)
            self._send(status, {
                "api_version": "v1",
                "ok": False,
                "error": {"code": error.code, "message": error.message},
                "request_id": request_id,
            })
            context.audit.record({
                "request_id": request_id,
                "method": method,
                "path": path,
                "outcome": "error",
                "code": error.code,
                "message": error.message,
            })
        except Exception as error:  # noqa: BLE001 - never leak internals to clients
            self._send(500, {
                "api_version": "v1",
                "ok": False,
                "error": {"code": "INTERNAL", "message": "internal error"},
                "request_id": request_id,
            })
            context.audit.record({
                "request_id": request_id,
                "method": method,
                "path": path,
                "outcome": "error",
                "code": "INTERNAL",
                "message": str(error),
            })

    def _authenticate(self, context: ApiContext) -> None:
        header = self.headers.get("Authorization", "")
        expected = "Bearer " + context.token
        if not hmac.compare_digest(header, expected):
            raise Unauthorized("missing or invalid bearer token")

    def _read_json(self) -> Any:
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise InvalidRequest("Content-Length is required")
        try:
            length = int(length_header)
        except ValueError:
            raise InvalidRequest("Content-Length is not a number") from None
        if length < 0 or length > MAX_BODY_BYTES:
            raise LimitExceeded("request body exceeds %d bytes" % MAX_BODY_BYTES)
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InvalidRequest("body is not valid JSON") from None
        if not isinstance(body, dict):
            raise InvalidRequest("body must be a JSON object")
        return body

    # -- routes -------------------------------------------------------------

    def _handle_get(self, context: ApiContext, path: str, query: Dict[str, List[str]]) -> Any:
        controller = context.controller
        with context.lock:
            if path == "/api/v1/health":
                info = controller.info()
                health = controller.health()
                return {
                    "status": health.status,
                    "controller": info.id,
                    "simulated": info.simulated,
                    "uptime_s": round(health.uptime_s, 3),
                }
            if path == "/api/v1/capabilities":
                return {
                    "capabilities": sorted(controller.capabilities()),
                    "simulated": controller.info().simulated,
                }
            if path == "/api/v1/boards":
                return [context.board_ref()]
            if path.startswith("/api/v1/boards/"):
                board_id = unquote(path[len("/api/v1/boards/"):])
                if board_id != context.board_ref()["id"]:
                    raise NotFound("board %r is not attached to this controller" % board_id)
                return context.board_ref()
            if path == "/api/v1/measurements":
                return self._measurements(context)
            if path == "/api/v1/serial/logs":
                since = _query_int(query, "since", 0)
                limit = _query_int(query, "limit", 200)
                limit = max(0, min(limit, MAX_SERIAL_LIMIT))
                lines, next_index = controller.serial_logs(since, limit)
                return {"lines": lines, "next_index": next_index}
            match = _JOB_ITEM.match(path)
            if match:
                if match.group(2) == "/results":
                    return self._job_results(context, match.group(1))
                if match.group(2) is None:
                    return context.orchestrator.get(match.group(1)).view()
        raise NotFound("no such endpoint: %s" % path)

    def _job_results(self, context: ApiContext, job_id: str) -> Dict[str, Any]:
        job = context.orchestrator.get(job_id)
        if job.state == "CANCELLED":
            raise Conflict("job %s was cancelled and has no result" % job.id)
        if not st.is_terminal(job.state):
            raise Conflict("job %s has not finished (%s)" % (job.id, job.state))
        if not job.evidence_path:
            raise NotImplementedYet(
                "no evidence was recorded for job %s" % job.id)
        result = {
            "BLOCKED": "BLOCKED",
            "TIMED_OUT": "TIMED_OUT",
        }.get(job.state, job.evaluation_result)
        return {
            "job_id": job.id,
            "result": result,
            "evidence_path": job.evidence_path,
        }

    def _handle_post(self, context: ApiContext, path: str, body: Dict[str, Any]) -> Any:
        controller = context.controller
        with context.lock:
            if path == "/api/v1/power/enable":
                context.validate_request("power_enable_request", body)
                return {"state": controller.power_enable(body["max_duration_ms"])}
            if path == "/api/v1/power/disable":
                return {"state": controller.power_disable()}
            if path == "/api/v1/gpio/read":
                context.validate_request("gpio_read_request", body)
                return {"pin": body["pin"], "value": controller.gpio_read(body["pin"])}
            if path == "/api/v1/gpio/write":
                context.validate_request("gpio_write_request", body)
                return {
                    "pin": body["pin"],
                    "value": controller.gpio_write(body["pin"], body["value"]),
                }
            if path == "/api/v1/reset":
                context.validate_request("reset_request", body)
                return {"result": controller.reset(body["method"])}
            if path == "/api/v1/estop":
                return {"result": controller.emergency_stop()}
            if path == "/api/v1/jobs":
                context.validate_request("job_create_request", body)
                job = context.orchestrator.create_job(body)
                return context.orchestrator.run(job.id).view()
            match = _JOB_ITEM.match(path)
            if match:
                job_id, suffix = match.group(1), match.group(2)
                if suffix == "/cancel":
                    return context.orchestrator.cancel(job_id).view()
                if suffix == "/approve":
                    context.validate_request("job_approve_request", body)
                    return context.orchestrator.approve(job_id, body["gate"]).view()
                if suffix == "/results":
                    raise NotImplementedYet("evidence records arrive in Phase 6")
        raise NotFound("no such endpoint: %s" % path)

    def _measurements(self, context: ApiContext) -> Dict[str, Any]:
        controller = context.controller
        measurements: List[Dict[str, Any]] = []
        unavailable: List[str] = []
        for sensor in context.profile.get("sensors", []) or []:
            sensor_id = str(sensor.get("name", ""))
            if not sensor_id:
                continue
            try:
                value = controller.measure(sensor_id)
            except NotFound:
                unavailable.append(sensor_id)
                continue
            measurements.append({
                "sensor_id": value.sensor_id,
                "unit": value.unit,
                "value": value.value,
                "validity": value.validity,
                "timestamp": value.timestamp,
                "reference_instrument": value.reference_instrument,
            })
        return {"measurements": measurements, "unavailable_sensors": unavailable}

    # -- transport ----------------------------------------------------------

    def _send(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def _query_int(query: Dict[str, List[str]], name: str, default: int) -> int:
    values = query.get(name)
    if not values:
        return default
    try:
        return int(values[0])
    except (TypeError, ValueError):
        raise InvalidRequest("query parameter %r must be an integer" % name) from None


def create_server(
    controller: Controller,
    profile: Dict[str, Any],
    token: str,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    audit_path: Optional[str] = None,
    orchestrator: Optional[Orchestrator] = None,
    evidence_dir: Optional[str] = None,
) -> HilServer:
    if not token:
        raise ValueError("a bearer token is required; the API never runs unauthenticated")
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("the controller API binds to localhost only; "
                         "remote exposure needs an explicit reviewed change")
    audit = AuditLog(audit_path or os.path.join(
        os.path.expanduser("~"), ".esp32-hil", "audit.jsonl"))
    context = ApiContext(
        controller=controller,
        profile=profile,
        token=token,
        audit=audit,
        api_schema=hschema.load_and_check(API_SCHEMA_PATH),
        orchestrator=orchestrator or Orchestrator(
            controller, profile,
            evidence_dir=evidence_dir or os.path.join(ROOT, "evidence")),
    )
    return HilServer((host, port), context)
