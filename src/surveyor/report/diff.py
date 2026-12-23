"""Compare two reports (SPEC-07 R-07.11)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from surveyor.report.json_io import load_report
from surveyor.report.models import Report


def _report(report: Report | str | Path, sink: str | Path | None) -> Report:
    if isinstance(report, Report):
        return report
    if sink is None:
        return load_report(report)
    from surveyor.io.sinks import load_run

    return load_run(sink, str(report))


class Side(BaseModel):
    fingerprint: str
    config_digest: str
    versions: dict[str, str]


class ScoreChange(BaseModel):
    a: float | None
    b: float | None
    delta: float | None


class TextChange(BaseModel):
    a: str | None
    b: str | None


class CheckChange(ScoreChange):
    severity_a: str
    severity_b: str


class ReportDiff(BaseModel):
    a: Side
    b: Side
    same_data: bool
    """The two reports describe the same rows and columns."""
    same_tool: bool
    """Same package, rubric, configuration and check versions. If false, a change can come from
    the tool and not from the data."""
    overall: ScoreChange
    verdict: TextChange
    grade: TextChange
    categories: dict[str, ScoreChange]
    checks: dict[str, CheckChange]
    added: list[str]
    removed: list[str]

    def to_text(self) -> str:
        return _text(self)


def diff(
    a: Report | str | Path, b: Report | str | Path, sink: str | Path | None = None
) -> ReportDiff:
    """What changed from report ``a`` to report ``b``.

    Each is a report or the path of a report file. With ``sink``, each is the ``run_id`` of a run
    stored in the report tables of that sink (``uc://catalog.schema`` or a folder).
    """
    first, second = (_report(r, sink) for r in (a, b))
    in_a = {r.check_id: r for r in first.results}
    in_b = {r.check_id: r for r in second.results}
    shared = [name for name in in_a if name in in_b]
    side_a, side_b = _side(first), _side(second)
    return ReportDiff(
        a=side_a,
        b=side_b,
        same_data=side_a.fingerprint == side_b.fingerprint,
        same_tool=side_a.versions == side_b.versions
        and side_a.config_digest == side_b.config_digest
        and all(in_a[n].check_version == in_b[n].check_version for n in shared),
        overall=_change(first.overall.score, second.overall.score),
        verdict=TextChange(a=first.overall.verdict.value, b=second.overall.verdict.value),
        grade=TextChange(a=first.overall.grade, b=second.overall.grade),
        categories={
            name: _change(score.score, second.category_scores[name].score)
            for name, score in first.category_scores.items()
            if name in second.category_scores
        },
        checks={
            name: CheckChange(
                **_change(in_a[name].score, in_b[name].score).model_dump(),
                severity_a=in_a[name].severity.value,
                severity_b=in_b[name].severity.value,
            )
            for name in shared
        },
        added=sorted(set(in_b) - set(in_a)),
        removed=sorted(set(in_a) - set(in_b)),
    )


def _side(report: Report) -> Side:
    return Side(
        fingerprint=report.dataset.fingerprint,
        config_digest=report.config_digest,
        versions={
            "surveyor": report.surveyor_version,
            "rubric": report.rubric_version,
            "schema": report.schema_version,
        },
    )


def _change(a: float | None, b: float | None) -> ScoreChange:
    return ScoreChange(a=a, b=b, delta=None if a is None or b is None else b - a)


def _text(d: ReportDiff) -> str:
    from surveyor.report.digest import format_score

    def row(name: str, change: ScoreChange, more: str = "") -> str:
        # The change of the two numbers as shown, so that 0.97 -> 0.96 never reads "-0.00".
        shown = (
            None
            if change.a is None or change.b is None
            else float(format_score(change.b)) - float(format_score(change.a))
        )
        delta = "n/a" if shown is None else f"{shown:+.2f}"
        return f"  {name}: {format_score(change.a)} -> {format_score(change.b)} ({delta}){more}"

    lines = [
        "Same data: " + ("yes" if d.same_data else "no, the rows or columns differ"),
        "Same tool: "
        + ("yes" if d.same_tool else "no, the package, rubric, configuration or a check differs"),
        f"Verdict: {d.verdict.a} -> {d.verdict.b}",
        f"Grade: {d.grade.a or 'n/a'} -> {d.grade.b or 'n/a'}",
        row("Overall", d.overall).strip(),
        "Categories:",
        *[row(name, change) for name, change in d.categories.items()],
        "Checks that changed:",
    ]
    changed = [
        row(name, c, f", {c.severity_a} -> {c.severity_b}")
        for name, c in d.checks.items()
        if c.a != c.b or c.severity_a != c.severity_b
    ]
    lines += changed or ["  none"]
    if d.added:
        lines.append("Checks only in the second report: " + ", ".join(d.added))
    if d.removed:
        lines.append("Checks only in the first report: " + ", ".join(d.removed))
    return "\n".join(lines) + "\n"
