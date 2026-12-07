"""JSONL audit log with secret redaction."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

_SECRET_KEYS = {"token", "authorization", "password", "secret", "api_key"}


def _redact(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {
            name: ("[redacted]" if name.lower() in _SECRET_KEYS else _redact(item, name))
            for name, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if key.lower() in _SECRET_KEYS:
        return "[redacted]"
    return value


class AuditLog:
    def __init__(self, path: str) -> None:
        self.path = path

    def record(self, event: Dict[str, Any]) -> None:
        payload = _redact(dict(event))
        payload.setdefault(
            "at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        parent = os.path.dirname(self.path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(self.path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")

    def read(self) -> List[Dict[str, Any]]:
        if not os.path.isfile(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
