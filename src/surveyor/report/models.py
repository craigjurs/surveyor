"""The report (SPEC-00 4.8) and its JSON Schema.

``python -m surveyor.report.models --write-schema`` regenerates the committed schema file. Python
prints a harmless RuntimeWarning because the package imports this module first.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from surveyor.core.check import CheckResult
from surveyor.core.scoring import CategoryScore, OverallScore
from surveyor.core.task import TaskSpec

SCHEMA_VERSION = "1.6"
REPORT_STEM = "surveyor-report"
WORK_DIR_VARIABLE = "SURVEYOR_WORK_DIR"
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


class TextStats(BaseModel):
    """What a corpus of text holds (SPEC-06 section 6, proposal 0050)."""

    n_records: int = Field(ge=0)
    kinds: dict[str, int]
    """Records by kind: ``text``, ``pair``, ``chat`` or ``document``."""
    token_method: str
    """``tiktoken:cl100k_base``, or ``estimate`` (words and characters)."""
    token_quantiles: dict[str, float]
    """Tokens of a record at the 1st, 5th, 25th, 50th, 75th, 95th and 99th percentile."""
    embedder: str
    files_found: int | None = Field(default=None, ge=0)
    """A folder: the files in it. None for a file or a table of records."""
    files_read: int | None = Field(default=None, ge=0)
    files_not_read: dict[str, int] = {}
    """Reason -> files that were found and not read."""


class DatasetInfo(BaseModel):
    n_rows: int = Field(ge=0)
    n_columns: int = Field(ge=0)
    columns: list[ColumnInfo]
    fingerprint: str
    source: str | None = None
    warnings: list[str] = []
    schema_overrides: dict[str, str] = {}
    # Added in 1.4 (SPEC-09 R-09.8). A report from an older version has none of them.
    source_ref: str | None = None
    """A table reference such as ``uc://catalog.schema.table``, or the file name."""
    table_version: int | None = None
    total_rows: int | None = Field(default=None, ge=0)
    """Rows in the source. ``n_rows`` is how many of them were loaded and surveyed."""
    loaded_rows: int | None = Field(default=None, ge=0)
    sample_fraction: float | None = Field(default=None, ge=0.0, le=1.0)
    sampling_method: str | None = None
    """``none``, ``hash_rows`` or ``hash_groups``."""
    # Added in 1.6 (SPEC-06). Only a text task fills it.
    text_stats: TextStats | None = None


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
    # Added in 1.4. It changes with every run, like ``generated_at``.
    run_id: str | None = None

    def to_json(self, path: str | Path | None = None) -> Path:
        """Write the report as JSON and return the path. With no path, it goes to the working
        folder (``work_dir()``) as ``surveyor-report.json``."""
        from surveyor.report.json_io import dumps

        return _write(path or work_dir() / f"{REPORT_STEM}.json", dumps(self))

    def to_html(self, path: str | Path | None = None) -> Path:
        """Write the report as one self-contained HTML file and return the path. With no path, it
        goes to the working folder as ``surveyor-report.html``."""
        from surveyor.report.html import render

        return _write(path or work_dir() / f"{REPORT_STEM}.html", render(self))

    def write_to(self, sink: str | Path) -> Any:
        """Append this report to the two report tables of ``sink`` (SPEC-09 4.7).

        ``sink`` is ``uc://catalog.schema`` or a local folder. Returns what was written.
        """
        from surveyor.io.sinks import write_report

        return write_report(self, sink)

    def _repr_html_(self) -> str:
        """A notebook shows the report itself (SPEC-09 R-09.25).

        The report is a whole page with its own styles, so it goes into a frame.
        """
        import html

        from surveyor.report.html import render

        page = html.escape(render(self), quote=True)
        return (
            f'<iframe srcdoc="{page}" title="Surveyor report" '
            'style="width:100%;height:720px;border:1px solid #ccc"></iframe>'
        )


def work_dir() -> Path:
    """The working folder: ``SURVEYOR_WORK_DIR``, or ``./surveyor-work`` (SPEC-09 R-09.25)."""
    return Path(os.environ.get(WORK_DIR_VARIABLE) or "surveyor-work")


def make_run_id(report: Report) -> str:
    """16 hex characters that name one run (SPEC-09 4.7)."""
    parts = [
        report.dataset.fingerprint,
        report.config_digest,
        report.surveyor_version,
        report.rubric_version,
        report.schema_version,
        report.generated_at.isoformat(),
    ]
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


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
