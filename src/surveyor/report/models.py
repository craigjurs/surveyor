"""The report (SPEC-00 4.8) and its JSON Schema.

``python -m surveyor.report.models --write-schema`` regenerates the committed schema file. Python
prints a harmless RuntimeWarning because the package imports this module first.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from surveyor.core.check import CheckResult
from surveyor.core.scoring import CategoryScore, OverallScore
from surveyor.core.task import TaskSpec

SCHEMA_VERSION = "1.3"
SCHEMA_DIR = Path(__file__).parent / "schema"


class ColumnInfo(BaseModel):
    name: str
    dtype: str
    inferred: str | None = None
    missing_rate: float = Field(ge=0.0, le=1.0)
    # Added in 1.1. The defaults let this version read 1.0 reports.
    n_missing: int | None = Field(default=None, ge=0)
    n_unique: int | None = Field(default=None, ge=0)
    unique_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    overridden: bool = False
    notes: list[str] = []


class DatasetInfo(BaseModel):
    n_rows: int = Field(ge=0)
    n_columns: int = Field(ge=0)
    columns: list[ColumnInfo]
    fingerprint: str
    source: str | None = None
    warnings: list[str] = []
    schema_overrides: dict[str, str] = {}


class ReportRubric(BaseModel):
    """The weights that applied to this run (SPEC-07 R-07.14)."""

    categories: dict[str, float]
    checks: dict[str, float]


class Report(BaseModel):
    schema_version: str
    surveyor_version: str
    rubric_version: str
    generated_at: datetime
    seed: int
    task: TaskSpec
    config_digest: str
    dataset: DatasetInfo
    results: list[CheckResult]
    category_scores: dict[str, CategoryScore]
    overall: OverallScore
    environment: dict[str, str]
    # Added in 1.3. A report from an older version has none.
    rubric: ReportRubric | None = None

    def to_json(self, path: str | Path) -> Path:
        """Write the report as JSON and return the path."""
        from surveyor.report.json_io import dumps

        return _write(path, dumps(self))

    def to_html(self, path: str | Path) -> Path:
        """Write the report as one self-contained HTML file and return the path."""
        from surveyor.report.html import render

        return _write(path, render(self))


def _write(path: str | Path, text: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def report_schema() -> dict[str, Any]:
    """JSON Schema for the current report version, generated from the models."""
    schema = Report.model_json_schema(mode="serialization")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"Surveyor report {SCHEMA_VERSION}",
        **{k: v for k, v in schema.items() if k != "title"},
    }


def schema_path(version: str = SCHEMA_VERSION) -> Path:
    return SCHEMA_DIR / f"report-{version}.json"


def schema_text() -> str:
    return json.dumps(report_schema(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Print or write the report JSON Schema.")
    parser.add_argument("--write-schema", action="store_true", help="write the committed file")
    if parser.parse_args(argv).write_schema:
        print(f"Wrote {_write(schema_path(), schema_text())}")
    else:
        print(schema_text(), end="")


if __name__ == "__main__":
    main()
