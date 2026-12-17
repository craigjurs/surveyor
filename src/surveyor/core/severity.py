"""Severity lives in its own module so scoring and the check contract can both import it."""

from __future__ import annotations

from enum import Enum


class Severity(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    INFO = "info"
    SKIPPED = "skipped"
    ERROR = "error"
