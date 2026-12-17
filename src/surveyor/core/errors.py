"""Exceptions and the fixed list of error codes shown to agents (SPEC-00 R-00.34).

Codes are public API. Add new ones; never rename or reuse an old one.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import Any


class ErrorCode(str, Enum):
    """Every code that can appear in ``{"error": {"code": ...}}``."""

    INPUT_NOT_FOUND = "INPUT_NOT_FOUND"  # the path does not exist
    UNSUPPORTED_FORMAT = "UNSUPPORTED_FORMAT"  # no loader for this kind of input
    INPUT_UNREADABLE = "INPUT_UNREADABLE"  # the file exists but could not be parsed
    MISSING_EXTRA = "MISSING_EXTRA"  # an optional dependency is not installed
    TARGET_NOT_FOUND = "TARGET_NOT_FOUND"  # the target column is not in the data
    COLUMN_NOT_FOUND = "COLUMN_NOT_FOUND"  # another declared column is not in the data
    INVALID_TASK = "INVALID_TASK"  # unknown task, or not supported by this version
    CONFIG_ERROR = "CONFIG_ERROR"  # unknown key or bad value in the configuration
    UNKNOWN_CHECK = "UNKNOWN_CHECK"  # no check with this ID
    USAGE = "USAGE"  # the command line itself is wrong
    OUTPUT_ERROR = "OUTPUT_ERROR"  # a report could not be written
    REGISTRY_ERROR = "REGISTRY_ERROR"  # a check is badly defined
    INTERNAL = "INTERNAL"  # a bug in Surveyor

    # Reserved for SPEC-09 (proposals 0002 and 0003).
    INVALID_REFERENCE = "INVALID_REFERENCE"
    SOURCE_NOT_ALLOWED = "SOURCE_NOT_ALLOWED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    TOO_LARGE_FOR_TASK = "TOO_LARGE_FOR_TASK"
    SCAN_NOT_FOUND = "SCAN_NOT_FOUND"
    BUSY = "BUSY"


class SurveyorError(Exception):
    """Base class. ``hint`` says what to do next in one sentence."""

    default_code = ErrorCode.INTERNAL
    exit_code = 3

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        hint: str = "",
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.hint = hint
        self.details = dict(details or {})

    def to_dict(self) -> dict[str, Any]:
        """The error document printed by ``--json``."""
        return error_document(self.code, self.message, self.hint, self.details)


class InputError(SurveyorError):
    """The data, path or task given by the user cannot be used."""

    default_code = ErrorCode.INPUT_UNREADABLE
    exit_code = 2


class ConfigError(SurveyorError):
    """The configuration has an unknown key or a bad value."""

    default_code = ErrorCode.CONFIG_ERROR
    exit_code = 2


class RegistryError(SurveyorError):
    """A check class breaks the check contract."""

    default_code = ErrorCode.REGISTRY_ERROR


def error_document(
    code: ErrorCode, message: str, hint: str = "", details: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    return {
        "error": {
            "code": code.value,
            "message": message,
            "hint": hint,
            "details": dict(details or {}),
        }
    }
