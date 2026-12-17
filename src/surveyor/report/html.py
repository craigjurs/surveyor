"""Render a report as one self-contained HTML file (SPEC-00 4.9)."""

from __future__ import annotations

from typing import Any

from jinja2 import Environment, PackageLoader, StrictUndefined
from markupsafe import Markup

from surveyor.core.check import CATEGORIES, CheckResult
from surveyor.report import figures
from surveyor.report.models import Report

SEVERITY_ICONS = {
    "pass": "✓",
    "warn": "!",
    "fail": "✕",
    "info": "i",
    "skipped": "-",
    "error": "?",
}


def render(report: Report) -> str:
    env = Environment(
        loader=PackageLoader("surveyor.report", "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["number"] = _number
    env.filters["score"] = _score
    known = [*CATEGORIES, *sorted(set(report.category_scores) - set(CATEGORIES))]
    groups = [
        (name, report.category_scores[name], [r for r in report.results if r.category == name])
        for name in known
        if name in report.category_scores
    ]
    titles = {r.check_id: r.title for r in report.results}
    return env.get_template("report.html.j2").render(
        report=report,
        groups=groups,
        titles=titles,
        blocking=[r for r in report.results if r.check_id in report.overall.blocking_failures],
        icons=SEVERITY_ICONS,
        evidence_of=_evidence,
        figures_of=_figures,
    )


def _evidence(result: CheckResult) -> dict[str, Any]:
    return {k: v for k, v in result.evidence.items() if k != "_figures"}


def _figures(result: CheckResult) -> list[dict[str, Any]]:
    specs = result.evidence.get("_figures")
    out: list[dict[str, Any]] = []
    for spec in specs if isinstance(specs, list) else []:
        if not isinstance(spec, dict):
            continue
        svg = figures.to_svg(spec)
        table = figures.to_table(spec)
        out.append(
            {
                "title": str(spec.get("title", "Figure")),
                "svg": Markup(svg) if svg else None,  # drawn by matplotlib, which escapes text
                "headers": table[0] if table else None,
                "rows": table[1] if table else None,
                "data": spec.get("data"),
            }
        )
    return out


def _score(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _number(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)
