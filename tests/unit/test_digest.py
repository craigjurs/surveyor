"""The digest and the comparison of reports (SPEC-07 R-07.11, R-07.14, R-07.15)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import surveyor
from surveyor.cli.main import app
from surveyor.core.check import CheckResult
from surveyor.core.scoring import Rubric, aggregate
from surveyor.report.digest import digest, format_metric, format_score, impact, priority_order
from surveyor.report.json_io import dumps, loads
from surveyor.report.models import Report, ReportRubric
from surveyor.testing import synth
from tests.conftest import EXPLANATION, IRIS, cli_runner

cli = cli_runner()


def result(check_id: str, score: float | None, **more: Any) -> CheckResult:
    severity = more.pop("severity", None) or (
        "skipped"
        if score is None
        else "pass"
        if score >= 0.8
        else "warn"
        if score >= 0.5
        else "fail"
    )
    body: dict[str, Any] = {
        "check_id": check_id,
        "check_version": "1.0.0",
        "category": check_id.split(".")[0],
        "title": check_id.split(".")[1].title(),
        "score": score,
        "severity": severity,
        "confidence": 1.0,
        "blocking": False,
        "summary": f"About {check_id}.",
        "evidence": {},
        "recommendations": [],
        "explanation": EXPLANATION,
    }
    return CheckResult(**{**body, **more})


def report_with(
    results: list[CheckResult],
    categories: dict[str, float],
    checks: dict[str, float] | None = None,
) -> Report:
    rubric = Rubric(rubric_version="t", categories=categories, checks=checks or {})
    scores, overall = aggregate(results, rubric, len(results))
    base = surveyor.survey(pd.DataFrame({"x": [1, 2, 3]}), config={"enabled": ["quality.size"]})
    return base.model_copy(
        update={
            "results": results,
            "category_scores": scores,
            "overall": overall,
            "rubric": ReportRubric(
                categories=categories,
                checks={r.check_id: rubric.checks.get(r.check_id, 1.0) for r in results},
            ),
        }
    )


@pytest.mark.req("R-07.14")
def test_the_report_holds_the_weights_that_applied() -> None:
    df = synth.make_tabular(n=300, seed=1)[0]
    report = surveyor.survey(df, task="classification", target="target")
    assert report.schema_version >= "1.3"
    assert report.rubric is not None
    weighted = {k: c.weight for k, c in report.category_scores.items() if c.weight}
    assert report.rubric.categories == weighted  # a category of another task has no weight
    assert set(report.rubric.checks) == {r.check_id for r in report.results}
    assert report.rubric.checks["target.leakage"] == 2.0
    assert report.rubric.checks["quality.size"] == 1.0
    assert loads(dumps(report)).rubric == report.rubric


@pytest.mark.req("R-07.14")
def test_an_older_report_has_no_rubric() -> None:
    body = json.loads(dumps(surveyor.survey(IRIS)))
    del body["rubric"]
    body["schema_version"] = "1.2"
    old = loads(json.dumps(body))
    assert old.rubric is None
    assert digest(old).overall_score == digest(loads(dumps(surveyor.survey(IRIS)))).overall_score


@pytest.mark.req("R-07.15")
def test_formats() -> None:
    assert [format_score(v) for v in (0.0, 0.7849, 0.785001, 1, None)] == [
        "0.00",
        "0.78",
        "0.79",
        "1.00",
        "n/a",
    ]
    numbers = (0.0, 0.000123456, 0.0499, 0.5, 5.61798, 49.9011, 109.083, 1234.5, 98765.4, -0.25)
    assert [format_metric(v) for v in numbers] == [
        "0",
        "0.000123",
        "0.0499",
        "0.500",
        "5.62",
        "49.9",
        "109",
        "1230",
        "98800",
        "-0.250",
    ]
    assert format_metric(1309) == "1309"
    assert format_metric(True) == "true"
    assert format_metric(float("inf")) == "inf"


@pytest.mark.req("R-07.15")
def test_the_priority_list_is_ordered_by_impact() -> None:
    results = [
        result("quality.b", 0.6),
        result("quality.a", 0.6),  # the same impact as quality.b: the ID decides
        result("target.low", 0.7),  # the category weighs more, so it comes first
        result("target.heavy", 0.75),  # a check weight of 3
        result("target.fine", 0.95),
        result("quality.broken", None, severity="error"),
        result("quality.skip", None),
        result("coverage.stop", 0.4, blocking=True),
    ]
    report = report_with(
        results, {"quality": 0.2, "target": 0.6, "coverage": 0.2}, {"target.heavy": 3.0}
    )
    assert report.overall.blocking_failures == ["coverage.stop"]
    order = [r.check_id for r in priority_order(report)]
    assert order == ["coverage.stop", "target.heavy", "target.low", "quality.a", "quality.b"]
    assert impact(report, results[3]) == pytest.approx(0.6 * 3 * 0.25)

    found = digest(report)
    assert [c.check_id for c in found.priorities] == order[:3]
    assert found.n_not_passing == 5
    assert found.priorities[0].blocking
    assert found.priorities[1].impact == "0.450"
    assert found.passing == ["target.fine"]
    assert found.errors == ["quality.broken"]
    assert found.n_skipped == 1
    assert [c.check_id for c in digest(report, top=None).priorities] == order
    assert digest(report, top=1).n_not_passing == 5


@pytest.mark.req("R-07.15")
def test_the_digest_quotes_the_report() -> None:
    df = synth.with_leakage(synth.make_tabular(n=400, seed=3)[0], "target")
    report = surveyor.survey(df, task="classification", target="target")
    found = digest(report)
    assert found.verdict == "NO-GO"
    assert found.blocking_failures == ["target.leakage"]
    assert found.overall_score == format_score(report.overall.score)
    first = found.priorities[0]
    leakage = next(r for r in report.results if r.check_id == "target.leakage")
    assert (first.check_id, first.score, first.summary) == (
        "target.leakage",
        "0.00",
        leakage.summary,
    )
    assert first.next_step == leakage.recommendations[0]
    assert first.investigate == ["leakage-forensics"]
    assert "leakage" in first.learn_more
    assert first.metrics["n_leak"] == "1"

    text = found.to_markdown()
    assert text == digest(report).to_markdown()
    for expected in (
        "- Verdict: NO-GO",
        f"- Overall score: {found.overall_score}",
        "`target.leakage` (Target leakage): score 0.00, fail, blocking",
        "   - Playbooks: leakage-forensics",
        "## What looks good",
    ):
        assert expected in text


@pytest.mark.req("R-07.15", "R-01.13")
def test_the_digest_names_the_lopsided_columns() -> None:
    """``quality.balance`` informs. It has its own section and is not listed as "looks good"."""
    df = pd.DataFrame(
        {
            "plan": ["basic"] * 170 + ["pro"] * 30,
            "x": [float(i % 17) + i / 7 for i in range(200)],
            "y": [float(i % 13) * 1.5 + i / 11 for i in range(200)],
        }
    )
    found = digest(surveyor.survey(df))
    assert found.balance == (
        "The most lopsided column: plan (85.0% basic). Balance is listed for 1 column."
    )
    assert "quality.balance" not in found.passing
    text = found.to_markdown()
    assert "## Balance of the columns" in text and "plan (85.0% basic)" in text
    plain = digest(surveyor.survey(df[["x", "y"]]))
    assert plain.balance is None and "Balance of the columns" not in plain.to_markdown()


@pytest.mark.req("R-07.15", "R-09.21")
def test_digest_command(tmp_path: Path) -> None:
    surveyor.survey(IRIS).to_json("r.json")
    printed = cli.invoke(app, ["digest", "r.json"])
    assert printed.stdout == surveyor.digest("r.json").to_markdown()
    as_json = json.loads(cli.invoke(app, ["digest", "r.json", "--top", "0", "--json"]).stdout)
    assert as_json == surveyor.digest("r.json", top=None).model_dump(mode="json")
    missing = json.loads(cli.invoke(app, ["digest", "gone.json", "--json"]).stdout)
    assert missing["error"]["code"] == "INPUT_NOT_FOUND"


@pytest.mark.req("R-07.11")
def test_diff_of_clean_and_degraded_data(tmp_path: Path) -> None:
    clean = synth.make_tabular(n=600, seed=2)[0]
    worse = synth.with_missing(clean, cols=["x0", "x1", "x2"], rate=0.5, seed=2)
    a = surveyor.survey(clean, task="classification", target="target")
    b = surveyor.survey(worse, task="classification", target="target")
    found = surveyor.diff(a, b)
    assert not found.same_data
    assert found.same_tool
    assert found.overall.delta == pytest.approx(b.overall.score - a.overall.score)
    assert found.overall.delta < 0
    missing = found.checks["quality.missing"]
    assert missing.delta < -0.2
    assert missing.severity_a == "pass"
    assert missing.severity_b != "pass"
    assert found.categories["quality"].delta < 0
    assert found.verdict.a == a.overall.verdict.value
    assert found.grade.b == b.overall.grade
    assert (found.added, found.removed) == ([], [])
    assert found.a.versions == {
        "surveyor": surveyor.__version__,
        "rubric": "1.4.0",
        "schema": "1.5",
    }

    same = surveyor.diff(a, a)
    assert same.same_data and same.same_tool and same.overall.delta == 0
    assert "Checks that changed:\n  none" in same.to_text()
    assert "quality.missing: 1.00 -> " in found.to_text()


@pytest.mark.req("R-07.11")
def test_diff_text_shows_the_change_of_the_shown_scores() -> None:
    from surveyor.report.diff import CheckChange, _text

    report = surveyor.survey(synth.make_tabular(n=300, seed=2)[0], task="any")
    found = surveyor.diff(report, report)
    change = {
        "a": 0.9651,
        "b": 0.9649,
        "delta": -0.0002,
        "severity_a": "pass",
        "severity_b": "pass",
    }
    found.checks["quality.duplicates"] = CheckChange(**change)
    assert "quality.duplicates: 0.97 -> 0.96 (-0.01), pass -> pass" in _text(found)


@pytest.mark.req("R-07.11")
def test_diff_says_when_the_tool_changed(tmp_path: Path) -> None:
    a = surveyor.survey(IRIS)
    other_rubric = a.model_copy(update={"rubric_version": "9.9.9"})
    assert not surveyor.diff(a, other_rubric).same_tool
    assert surveyor.diff(a, other_rubric).same_data

    other_check = a.model_copy(
        update={"results": [r.model_copy(update={"check_version": "9.0.0"}) for r in a.results]}
    )
    assert not surveyor.diff(a, other_check).same_tool
    assert not surveyor.diff(a, surveyor.survey(IRIS, config={"seed": 5})).same_tool

    fewer = surveyor.survey(IRIS, config={"disabled": ["quality.size"]})
    found = surveyor.diff(a, fewer)
    assert found.removed == ["quality.size"]
    assert surveyor.diff(fewer, a).added == ["quality.size"]
    assert "Checks only in the first report: quality.size" in found.to_text()


@pytest.mark.req("R-07.11", "R-09.21")
def test_diff_command(tmp_path: Path) -> None:
    surveyor.survey(IRIS).to_json("a.json")
    surveyor.survey(IRIS, config={"disabled": ["quality.size"]}).to_json("out/b.json")
    as_json = json.loads(cli.invoke(app, ["diff", "a.json", "out/b.json", "--json"]).stdout)
    assert as_json == surveyor.diff("a.json", "out/b.json").model_dump(mode="json")
    assert cli.invoke(app, ["diff", "a.json", "out/b.json"]).stdout == (
        surveyor.diff("a.json", "out/b.json").to_text()
    )
    assert cli.invoke(app, ["diff", "a.json", "gone.json", "--json"]).exit_code == 2
