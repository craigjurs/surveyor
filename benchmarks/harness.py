"""Manifest parsing, the three kinds of test and the calibration report (SPEC-CAL 4)."""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict

from benchmarks.sources import load_source
from surveyor import Report, survey
from surveyor.testing import synth
from surveyor.testing.asserts import ladder_correlation

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

SurveyFn = Callable[..., Report]


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    phase: int = 0


class Bounds(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_score: float | None = None
    max_score: float | None = None


class Range(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min: float | None = None
    max: float | None = None


class Expect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: list[str] | None = None
    min_overall: float | None = None
    max_overall: float | None = None
    checks: dict[str, Bounds] = {}
    categories: dict[str, Bounds] = {}
    evidence: dict[str, dict[str, Range]] = {}
    """Limits on numbers in the evidence of a check: ``evidence."cluster.structure".k_gap``."""


class Dataset(_Entry):
    source: str
    task: str = "any"
    target: str | None = None
    time: str | None = None
    horizon: int | None = None
    drop: list[str] = []
    """Columns to leave out, such as the target of a dataset that is surveyed for clustering."""
    offline: bool = False
    sha256: str | None = None
    expect: Expect = Expect()


class Variant(_Entry):
    base: str
    transform: str
    args: dict[str, Any] = {}
    expect: Expect = Expect()


class Ladder(_Entry):
    base: str
    transform: str
    param: str
    values: list[float]
    args: dict[str, Any] = {}
    checks: list[str] = []
    also_overall: bool = False
    min_spearman: float = 0.9


class Ordering(_Entry):
    better: str
    worse: str
    metric: str = "overall"


class Sampling(_Entry):
    """A large synthetic table, surveyed whole and from smaller and smaller samples (SPEC-09 8).

    The overall score of every sample must stay within ``max_shift`` of the score of the whole
    table, so that loading a sample of a large table does not change the verdict.
    """

    rows: int
    fractions: list[float]
    max_shift: float = 0.05
    seed: int = 0


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: list[Dataset] = []
    variant: list[Variant] = []
    ladder: list[Ladder] = []
    ordering: list[Ordering] = []
    sampling: list[Sampling] = []


class Outcome(BaseModel):
    """Everything one run produced."""

    reports: dict[str, Report] = {}
    tests: dict[str, bool] = {}
    details: dict[str, str] = {}
    ladders: dict[str, dict[str, list[float | None]]] = {}
    skipped: list[str] = []

    def record(self, test: str, passed: bool, detail: str) -> None:
        self.tests[test] = passed
        self.details[test] = detail


def load_manifest(path: Path) -> Manifest:
    manifest = Manifest.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
    groups = (
        manifest.dataset,
        manifest.variant,
        manifest.ladder,
        manifest.ordering,
        manifest.sampling,
    )
    names = [entry.name for group in groups for entry in group]
    if repeated := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"manifest names are used twice: {repeated}")
    bases = {d.name for d in manifest.dataset}
    surveyed = bases | {v.name for v in manifest.variant}
    for entry in [*manifest.variant, *manifest.ladder]:
        if entry.base not in bases:
            raise ValueError(f"{entry.name}: unknown base {entry.base!r}")
    for order in manifest.ordering:
        for name in (order.better, order.worse):
            if name not in surveyed:
                raise ValueError(f"{order.name}: unknown dataset {name!r}")
    return manifest


def run(
    manifest: Manifest,
    *,
    offline: bool = False,
    only: str | None = None,
    phase: int | None = None,
    survey_fn: SurveyFn = survey,
    load_fn: Callable[..., pd.DataFrame] = load_source,
) -> Outcome:
    """Survey every entry and evaluate its tests.

    ``only`` keeps one named entry (and the datasets it needs). ``phase`` applies entries up to
    that phase. ``survey_fn`` and ``load_fn`` are replaced in unit tests.
    """

    def active(entry: _Entry) -> bool:
        return phase is None or entry.phase <= phase

    def chosen(entry: _Entry) -> bool:
        return active(entry) and (only is None or entry.name == only)

    orderings = [o for o in manifest.ordering if chosen(o)]
    ladders = [la for la in manifest.ladder if chosen(la)]
    needed = {name for o in orderings for name in (o.better, o.worse)}
    entries = {e.name: e for e in [*manifest.dataset, *manifest.variant]}
    samplings = [s for s in manifest.sampling if chosen(s)]
    if only and not (orderings or ladders or samplings or only in entries):
        raise ValueError(f"nothing in the manifest is called {only!r}")

    outcome = Outcome()
    datasets = {d.name: d for d in manifest.dataset}
    frames: dict[str, pd.DataFrame] = {}

    def skip(base: str) -> bool:
        return offline and not datasets[base].offline

    def frame(base: str) -> pd.DataFrame:
        if base not in frames:
            loaded = load_fn(datasets[base].source, sha256=datasets[base].sha256)
            frames[base] = loaded.drop(columns=datasets[base].drop)
        return frames[base]

    def flawed(base: str, transform: str, args: dict[str, Any]) -> pd.DataFrame:
        made: pd.DataFrame = getattr(synth, transform)(frame(base), **args)
        return made

    def scan(df: pd.DataFrame, base: str) -> Report:
        d = datasets[base]
        more = {} if d.horizon is None else {"horizon": d.horizon}
        return survey_fn(df, task=d.task, target=d.target, time=d.time, **more)

    for name, entry in entries.items():
        if not (chosen(entry) or (name in needed)):
            continue
        base = entry.base if isinstance(entry, Variant) else name
        if skip(base):
            outcome.skipped.append(name)
            continue
        if isinstance(entry, Variant):
            args = {**_target_arg(entry.transform, datasets[base]), **entry.args}
            report = scan(flawed(base, entry.transform, args), base)
        else:
            report = scan(frame(base), base)
        outcome.reports[name] = report
        _test_expectation(outcome, name, entry.expect, report)

    for ladder in ladders:
        if skip(ladder.base):
            outcome.skipped.append(ladder.name)
            continue
        reports = []
        for step in ladder.values:  # noqa: PD011
            fixed = _target_arg(ladder.transform, datasets[ladder.base])
            args = {**fixed, **ladder.args, ladder.param: step}
            reports.append(scan(flawed(ladder.base, ladder.transform, args), ladder.base))
        _test_ladder(outcome, ladder, reports)

    for entry in samplings:
        _test_sampling(outcome, entry, survey_fn)

    for order in orderings:
        if order.better in outcome.reports and order.worse in outcome.reports:
            _test_ordering(outcome, order)
        else:
            outcome.skipped.append(order.name)
    return outcome


def _target_arg(transform: str, dataset: Dataset) -> dict[str, Any]:
    """Flaws that act on the target take its name from the dataset entry."""
    takes_target = "target" in getattr(synth, transform).__annotations__
    return {"target": dataset.target} if takes_target else {}


def metric(report: Report, name: str) -> float | None:
    """``overall``, a category name or a check ID."""
    if name == "overall":
        return report.overall.score
    if name in report.category_scores:
        return report.category_scores[name].score
    return next((r.score for r in report.results if r.check_id == name), None)


def _test_expectation(outcome: Outcome, name: str, expect: Expect, report: Report) -> None:
    errors = [r.check_id for r in report.results if r.error]
    outcome.record(f"{name}:no_errors", not errors, ", ".join(errors) or "no ERROR results")
    if expect.verdict is not None:
        verdict = report.overall.verdict.value
        outcome.record(f"{name}:verdict", verdict in expect.verdict, f"{verdict}")
    bounds = {
        "overall": Bounds(min_score=expect.min_overall, max_score=expect.max_overall),
        **expect.categories,
        **expect.checks,
    }
    for key, bound in bounds.items():
        if bound.min_score is None and bound.max_score is None:
            continue
        low = -math.inf if bound.min_score is None else bound.min_score
        high = math.inf if bound.max_score is None else bound.max_score
        score = metric(report, key)
        passed = score is not None and low <= score <= high
        outcome.record(f"{name}:{key}", passed, f"{show(score)}, allowed [{low:g}, {high:g}]")
    results = {r.check_id: r for r in report.results}
    for check, limits in expect.evidence.items():
        for key, limit in limits.items():
            value = results[check].evidence.get(key) if check in results else None
            low = -math.inf if limit.min is None else limit.min
            high = math.inf if limit.max is None else limit.max
            passed = isinstance(value, int | float) and low <= value <= high
            outcome.record(f"{name}:{check}.{key}", passed, f"{value}, allowed [{low:g}, {high:g}]")


def _test_ladder(outcome: Outcome, ladder: Ladder, reports: list[Report]) -> None:
    for key in [*ladder.checks, *(["overall"] if ladder.also_overall else [])]:
        scores = [metric(r, key) for r in reports]
        outcome.ladders.setdefault(ladder.name, {"value": list(ladder.values)})[key] = scores
        known = [s for s in scores if s is not None]
        if len(known) < len(scores):
            outcome.record(f"{ladder.name}:{key}", False, "some steps have no score")
            continue
        rho = ladder_correlation(known)
        outcome.record(f"{ladder.name}:{key}", rho <= -ladder.min_spearman, f"Spearman {rho:.3f}")


def sampling_table(rows: int, seed: int) -> pd.DataFrame:
    """A classification table of ``rows`` rows with a rare class, missing values and copies."""
    made = synth.make_tabular(n=2 * rows, seed=seed, signal=0.6)[0]
    made = synth.with_imbalance(made, "target", minority_share=0.03, seed=seed)
    made = made.head(rows).reset_index(drop=True)
    made = synth.with_missing(made, 0.12, cols=["x0", "x1", "c0"], seed=seed)
    return synth.with_duplicates(made, 0.04, seed=seed)


def _test_sampling(outcome: Outcome, entry: Sampling, survey_fn: SurveyFn) -> None:
    from surveyor.testing.fakes import FakeSparkFrame

    table = sampling_table(entry.rows, entry.seed)
    scores: list[float | None] = []
    loaded: list[float | None] = []
    for fraction in entry.fractions:
        limit = max(1, round(len(table) * fraction))
        report = survey_fn(
            FakeSparkFrame(table),
            task="classification",
            target="target",
            config={"connectors": {"max_load_rows": limit}},
        )
        scores.append(report.overall.score)
        loaded.append(report.dataset.sample_fraction)
    outcome.ladders[entry.name] = {
        "value": list(entry.fractions),
        "loaded_fraction": loaded,
        "overall": scores,
    }
    whole = scores[0]
    if whole is None or any(s is None for s in scores):
        outcome.record(f"{entry.name}:overall", False, "some steps have no score")
        return
    shift = max(abs(s - whole) for s in scores if s is not None)
    outcome.record(
        f"{entry.name}:overall",
        shift <= entry.max_shift,
        f"largest shift {shift:.3f}, allowed {entry.max_shift:g}",
    )


def _test_ordering(outcome: Outcome, order: Ordering) -> None:
    better = metric(outcome.reports[order.better], order.metric)
    worse = metric(outcome.reports[order.worse], order.metric)
    passed = better is not None and worse is not None and better > worse
    outcome.record(order.name, passed, f"{show(better)} vs {show(worse)} on {order.metric}")


def summarise(outcome: Outcome, git_sha: str) -> dict[str, Any]:
    """The content of ``latest-summary.json`` (SPEC-CAL 6)."""
    from surveyor.describe import version_info

    versions = version_info()
    return {
        "git_sha": git_sha,
        "surveyor_version": versions.surveyor_version,
        "rubric_version": versions.rubric_version,
        "results": {
            name: {
                "overall": report.overall.score,
                "verdict": report.overall.verdict.value,
                "categories": {k: c.score for k, c in report.category_scores.items()},
                "checks": {r.check_id: r.score for r in report.results},
            }
            for name, report in outcome.reports.items()
        },
        "tests": {name: "pass" if ok else "fail" for name, ok in outcome.tests.items()},
    }


def markdown(outcome: Outcome, summary: dict[str, Any], previous: dict[str, Any] | None) -> str:
    """The content of ``calibration.md`` (SPEC-CAL 4.5)."""
    n_failed = sum(not ok for ok in outcome.tests.values())
    seeds = sorted({r.seed for r in outcome.reports.values()})
    lines = [
        "# Calibration report",
        "",
        f"- Surveyor {summary['surveyor_version']}, rubric {summary['rubric_version']}",
        f"- Git commit: {summary['git_sha']}",
        f"- Seed: {', '.join(map(str, seeds)) or 'n/a'}",
        f"- Tests: {len(outcome.tests) - n_failed} passed, {n_failed} failed",
        f"- Skipped: {', '.join(outcome.skipped) or 'none'}",
        "",
        "## Tests",
        "",
        "| Test | Result | Detail |",
        "|---|---|---|",
        *(
            f"| {name} | {'pass' if ok else '**FAIL**'} | {outcome.details[name]} |"
            for name, ok in outcome.tests.items()
        ),
        "",
        "## Scores",
        "",
    ]
    categories = list(
        dict.fromkeys(c for r in summary["results"].values() for c in r["categories"])
    )
    lines += [
        f"| Dataset | Overall | Verdict | {' | '.join(categories)} |",
        "|---" * (3 + len(categories)) + "|",
    ]
    for name, row in summary["results"].items():
        cells = " | ".join(show(row["categories"].get(c)) for c in categories)
        lines.append(f"| {name} | {show(row['overall'])} | {row['verdict']} | {cells} |")
    for name, table in outcome.ladders.items():
        lines += [
            "",
            f"## Ladder: {name}",
            "",
            f"| {' | '.join(table)} |",
            "|---" * len(table) + "|",
        ]
        lines += [
            f"| {' | '.join(show(v) for v in step)} |" for step in zip(*table.values(), strict=True)
        ]
    lines += ["", "## Changes since last run", "", *_changes(summary, previous), ""]
    return "\n".join(lines)


def _changes(summary: dict[str, Any], previous: dict[str, Any] | None) -> list[str]:
    if previous is None:
        return ["No earlier summary to compare with."]
    lines = []
    for name, row in summary["results"].items():
        old = previous["results"].get(name)
        if old is None:
            lines.append(f"- {name}: new")
            continue
        for label, before, after in [
            ("verdict", old["verdict"], row["verdict"]),
            ("overall", show(old["overall"]), show(row["overall"])),
            *(
                (key, show(old["checks"].get(key)), show(score))
                for key, score in row["checks"].items()
            ),
        ]:
            if before != after:
                lines.append(f"- {name} {label}: {before} -> {after}")
    lines += [
        f"- {name}: not in this run"
        for name in previous["results"]
        if name not in summary["results"]
    ]
    for name, state in summary["tests"].items():
        before = previous["tests"].get(name)
        if before is not None and before != state:
            lines.append(f"- test {name}: {before} -> {state}")
    return lines or ["No changes."]


def show(score: float | None) -> str:
    return "n/a" if score is None else f"{score:.3f}"
