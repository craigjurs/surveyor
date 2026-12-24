"""The digest: a short, ordered summary of a report (SPEC-07 R-07.15 and 4.3).

The skills quote the numbers of a report in the forms this module writes, so the order and the
formatting here are versioned, tested code. ``format_score`` and ``format_metric`` are the two
forms. ``verify_numbers.py`` in the skills imports them.
"""

from __future__ import annotations

import math
from pathlib import Path

from pydantic import BaseModel

from surveyor.core.check import CheckResult
from surveyor.core.evidence import JSONValue
from surveyor.core.severity import Severity
from surveyor.report.json_io import load_report
from surveyor.report.models import Report

DEFAULT_TOP = 3
BALANCE_CHECK = "quality.balance"
MAX_METRICS = 8
NOT_PASSING = (Severity.FAIL, Severity.WARN)


def format_score(value: float | None) -> str:
    """Scores and confidences: two decimal places, or ``n/a``."""
    return "n/a" if value is None else f"{value:.2f}"


def format_metric(value: float) -> str:
    """Other numbers: whole numbers as they are, the rest with three significant figures."""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        return str(value)
    if not math.isfinite(value):
        return str(value)
    if value == 0:
        return "0"
    decimals = 2 - math.floor(math.log10(abs(value)))
    if decimals <= 0:
        return str(int(round(value, decimals)))
    return f"{value:.{decimals}f}"


class DigestCheck(BaseModel):
    check_id: str
    title: str
    category: str
    severity: str
    blocking: bool
    """The check failed and stops the verdict."""
    score: str
    confidence: str
    impact: str
    summary: str
    next_step: str | None
    metrics: dict[str, str]
    investigate: list[str]
    learn_more: list[str]


class DigestCategory(BaseModel):
    name: str
    score: str
    confidence: str
    weight: str
    n_checks: int


class Digest(BaseModel):
    verdict: str
    grade: str | None
    overall_score: str
    confidence: str
    held_back_by: list[str]
    task: dict[str, JSONValue]
    source: str | None
    n_rows: int
    total_rows: int | None = None
    """Rows in the source. More than ``n_rows`` when a large table was sampled."""
    sample_fraction: float | None = None
    n_columns: int
    surveyor_version: str
    rubric_version: str
    schema_version: str
    blocking_failures: list[str]
    categories: list[DigestCategory]
    priorities: list[DigestCheck]
    n_not_passing: int
    passing: list[str]
    errors: list[str]
    n_skipped: int
    warnings: list[str]
    balance: str | None = None
    """The summary of ``quality.balance``: which columns are lopsided. It informs and is no
    finding, so it is not in ``passing``."""

    def to_markdown(self) -> str:
        return _markdown(self)


def digest(report: Report | str | Path, top: int | None = DEFAULT_TOP) -> Digest:
    """Summarise a report. ``top`` limits the priority list; ``None`` keeps every entry."""
    if not isinstance(report, Report):
        report = load_report(report)
    ordered = priority_order(report)
    overall = report.overall
    task = {k: v for k, v in report.task.model_dump(mode="json").items() if v not in (None, [], {})}
    return Digest(
        verdict=overall.verdict.value,
        grade=overall.grade,
        overall_score=format_score(overall.score),
        confidence=format_score(overall.confidence),
        held_back_by=list(overall.held_back_by),
        task=task,
        source=report.dataset.source,
        n_rows=report.dataset.n_rows,
        total_rows=report.dataset.total_rows,
        sample_fraction=report.dataset.sample_fraction,
        n_columns=report.dataset.n_columns,
        surveyor_version=report.surveyor_version,
        rubric_version=report.rubric_version,
        schema_version=report.schema_version,
        blocking_failures=list(overall.blocking_failures),
        categories=[
            DigestCategory(
                name=name,
                score=format_score(c.score),
                confidence=format_score(c.confidence),
                weight=format_metric(c.weight),
                n_checks=c.n_checks,
            )
            for name, c in report.category_scores.items()
            if c.n_checks or c.weight
        ],
        priorities=[_entry(report, r) for r in (ordered if top is None else ordered[:top])],
        n_not_passing=len(ordered),
        passing=sorted(
            r.check_id
            for r in report.results
            if r.severity is Severity.PASS and r.check_id != BALANCE_CHECK
        ),
        balance=next(
            (
                r.summary
                for r in report.results
                if r.check_id == BALANCE_CHECK and r.severity is Severity.PASS
            ),
            None,
        ),
        errors=sorted(r.check_id for r in report.results if r.severity is Severity.ERROR),
        n_skipped=sum(r.severity is Severity.SKIPPED for r in report.results),
        warnings=list(report.dataset.warnings),
    )


def impact(report: Report, result: CheckResult) -> float:
    """``category weight x check weight x (1 - score)``, from the weights in the report."""
    if result.score is None:
        return 0.0
    if report.rubric is not None:
        category = report.rubric.categories.get(result.category, 0.0)
        check = report.rubric.checks.get(result.check_id, 1.0)
    else:  # a report from before schema 1.3
        scored = report.category_scores.get(result.category)
        category, check = (scored.weight if scored else 0.0), 1.0
    return category * check * (1.0 - result.score)


def priority_order(report: Report) -> list[CheckResult]:
    """Checks that did not pass: blocking failures first, then by impact, then by check ID."""
    blocking = set(report.overall.blocking_failures)
    found = [r for r in report.results if r.severity in NOT_PASSING]
    return sorted(found, key=lambda r: (r.check_id not in blocking, -impact(report, r), r.check_id))


def _entry(report: Report, result: CheckResult) -> DigestCheck:
    metrics = {
        key: format_metric(value) if isinstance(value, (int, float)) else str(value)
        for key, value in result.evidence.items()
        if isinstance(value, (bool, int, float, str)) and value is not None
    }
    return DigestCheck(
        check_id=result.check_id,
        title=result.title,
        category=result.category,
        severity=result.severity.value,
        blocking=result.check_id in report.overall.blocking_failures,
        score=format_score(result.score),
        confidence=format_score(result.confidence),
        impact=format_metric(impact(report, result)),
        summary=result.summary,
        next_step=result.recommendations[0] if result.recommendations else None,
        metrics=dict(list(metrics.items())[:MAX_METRICS]),
        investigate=list(result.investigate),
        learn_more=list(result.explanation.learn_more),
    )


def _markdown(d: Digest) -> str:
    task = ", ".join(f"{key} {value}" for key, value in d.task.items())
    lines = [
        "# Surveyor digest",
        "",
        f"- Verdict: {d.verdict}",
        f"- Grade: {d.grade or 'n/a'}",
        f"- Overall score: {d.overall_score}",
        f"- Confidence: {d.confidence}",
        f"- Task: {task}",
        f"- Data: {d.source or 'a table in memory'}, {d.n_rows} rows, {d.n_columns} columns"
        + (
            f" (a sample of {d.sample_fraction:.1%} of {d.total_rows} rows; row counts in the "
            "size and balance checks are estimates for the whole table)"
            if d.total_rows is not None and d.sample_fraction is not None and d.sample_fraction < 1
            else ""
        ),
        f"- Versions: surveyor {d.surveyor_version}, rubric {d.rubric_version}, "
        f"report schema {d.schema_version}",
    ]
    if d.held_back_by:
        lines.append(f"- Held back from GO by: {', '.join(_code(d.held_back_by))}")
    lines += ["", "## Blocking failures", ""]
    lines.append(", ".join(_code(d.blocking_failures)) if d.blocking_failures else "None.")
    lines += ["", "## Categories", "", "| Category | Score | Confidence | Weight | Checks |"]
    lines.append("|---|---|---|---|---|")
    lines += [
        f"| {c.name} | {c.score} | {c.confidence} | {c.weight} | {c.n_checks} |"
        for c in d.categories
    ]
    shown = len(d.priorities)
    lines += ["", f"## Priority list ({shown} of {d.n_not_passing} checks that did not pass)", ""]
    if not d.priorities:
        lines.append("Every scored check passed.")
    for position, c in enumerate(d.priorities, start=1):
        blocking = ", blocking" if c.blocking else ""
        lines.append(
            f"{position}. `{c.check_id}` ({c.title}): score {c.score}, {c.severity}{blocking}, "
            f"confidence {c.confidence}, impact {c.impact}"
        )
        lines.append(f"   - Summary: {c.summary}")
        if c.next_step:
            lines.append(f"   - Next step: {c.next_step}")
        if c.metrics:
            pairs = ", ".join(f"{key} {value}" for key, value in c.metrics.items())
            lines.append(f"   - Metrics: {pairs}")
        if c.investigate:
            lines.append(f"   - Playbooks: {', '.join(c.investigate)}")
        if c.learn_more:
            lines.append(f"   - Concepts: {', '.join(c.learn_more)}")
    lines += ["", "## What looks good", ""]
    lines.append(", ".join(_code(d.passing)) if d.passing else "No check passed.")
    if d.balance:
        lines += ["", "## Balance of the columns", "", f"{d.balance} (`{BALANCE_CHECK}`)"]
    if d.errors:
        lines += ["", "## Checks that could not run", "", ", ".join(_code(d.errors))]
    if d.warnings:
        lines += ["", "## Notes on the data", "", *[f"- {w}" for w in d.warnings]]
    return "\n".join(lines) + "\n"


def _code(names: list[str]) -> list[str]:
    return [f"`{name}`" for name in names]
