"""Exception types shared by controllers, safety policy and API.

Every error carries a stable machine code that the API envelope returns.
Codes are upper snake case and are documented in docs/architecture/hil-api.md.
"""

from __future__ import annotations


class HilError(Exception):
    code = "INTERNAL"

    def __init__(self, message: str, code: str = "") -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class InvalidRequest(HilError):
    code = "INVALID_REQUEST"


class InvalidBoard(HilError):
    code = "INVALID_BOARD"


class InvalidPin(HilError):
    code = "INVALID_PIN"


class SafetyBlocked(HilError):
    code = "SAFETY_BLOCKED"


class Conflict(HilError):
    code = "CONFLICT"


class Unauthorized(HilError):
    code = "UNAUTHORIZED"


class NotFound(HilError):
    code = "NOT_FOUND"


class ControllerFault(HilError):
    code = "CONTROLLER_FAULT"


class Timeout(HilError):
    code = "TIMEOUT"


class LimitExceeded(HilError):
    code = "LIMIT_EXCEEDED"


class NotImplementedYet(HilError):
    code = "NOT_IMPLEMENTED"
