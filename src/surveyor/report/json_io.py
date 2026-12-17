"""Read and write report JSON."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from surveyor.core.errors import ErrorCode, InputError
from surveyor.report.models import SCHEMA_VERSION, Report


def dumps(report: Report) -> str:
    """Stable JSON text: model field order, two-space indent, no NaN."""
    body = report.model_dump(mode="json")
    return json.dumps(body, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def loads(text: str) -> Report:
    """Parse a report of any known major version. Unknown fields are ignored."""
    try:
        body = json.loads(text)
        major = str(body["schema_version"]).split(".", 1)[0]
    except (json.JSONDecodeError, KeyError, TypeError):
        raise InputError(
            "This is not a Surveyor report.", hint="Pass a file written by 'surveyor scan'."
        ) from None
    if major != SCHEMA_VERSION.split(".", 1)[0]:
        raise InputError(
            f"Report schema {body['schema_version']} is not supported by this version.",
            code=ErrorCode.UNSUPPORTED_FORMAT,
            hint="Install the Surveyor version that wrote the report.",
        )
    try:
        return Report.model_validate(body)
    except ValidationError as exc:
        raise InputError(
            f"The report is damaged: {exc.error_count()} fields are missing or wrong.",
            hint="Run 'surveyor scan' again to make a new report.",
        ) from None


def load_report(path: str | Path) -> Report:
    path = Path(path)
    if not path.is_file():
        raise InputError(
            f"Report not found: {path}",
            code=ErrorCode.INPUT_NOT_FOUND,
            hint="Check the path and try again.",
        )
    return loads(path.read_text(encoding="utf-8"))
