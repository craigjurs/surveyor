from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from surveyor.core.check import CheckResult
from surveyor.core.scoring import (
    Rubric,
    aggregate,
    blend,
    grade_from_score,
    log_ramp,
    ramp,
    severity_from_score,
    worst,
)
from surveyor.core.severity import Severity
from tests.conftest import EXPLANATION

DEFAULT_RUBRIC = Rubric(
    rubric_version="1.0.0",
    categories={
        "quality": 1.0,
        "target": 1.0,
        "coverage": 1.0,
        "information": 1.0,
        "temporal": 1.0,
        "text": 1.0,
        "other": 0.0,
    },
)


def res(
    score: float | None,
    category: str = "quality",
    check_id: str = "quality.a",
    severity: Severity | None = None,
    confidence: float = 1.0,
    blocking: bool = False,
) -> CheckResult:
    if severity is None:
        severity = Severity.INFO if score is None else severity_from_score(score)
    return CheckResult(
        check_id=check_id,
        check_version="1.0.0",
        category=category,
        title="t",
        score=score,
        severity=severity,
        confidence=confidence,
        blocking=blocking,
        summary="s",
        evidence={},
        recommendations=[],
        explanation=EXPLANATION,
    )


@pytest.mark.parametrize(
    ("x", "good", "bad", "expected"),
    [
        (0.0, 0.0, 0.5, 1.0),
        (0.5, 0.0, 0.5, 0.0),
        (0.25, 0.0, 0.5, 0.5),
        (9.0, 0.0, 0.5, 0.0),
        (-9.0, 0.0, 0.5, 1.0),
        (1000, 1000, 30, 1.0),
        (30, 1000, 30, 0.0),
        (515, 1000, 30, 0.5),
        (5000, 1000, 30, 1.0),
        (0, 1000, 30, 0.0),
        (math.inf, 1000, 30, 1.0),
        (math.inf, 0.0, 0.5, 0.0),
        (0.1, 0.1, 0.1, 1.0),
        (0.2, 0.1, 0.1, 1.0),
        (0.0, 0.1, 0.1, 0.0),
    ],
)
def test_ramp(x: float, good: float, bad: float, expected: float) -> None:
    assert ramp(x, good, bad) == pytest.approx(expected)


numbers = st.floats(-1e6, 1e6)


@pytest.mark.req("R-00.19")
@given(numbers, numbers, numbers)
def test_ramp_stays_in_unit_interval(x: float, good: float, bad: float) -> None:
    assert 0.0 <= ramp(x, good, bad) <= 1.0


def test_ramp_rejects_nan() -> None:
    with pytest.raises(ValueError, match="NaN"):
        ramp(math.nan, 0, 1)


def test_log_ramp() -> None:
    assert log_ramp(10, good=100, bad=1) == pytest.approx(0.5)
    assert log_ramp(0, good=50, bad=5) == 0.0
    assert log_ramp(0, good=0.01, bad=1) == 1.0
    assert log_ramp(math.inf, good=50, bad=5) == 1.0
    with pytest.raises(ValueError, match="positive"):
        log_ramp(1, good=0, bad=1)


def test_blend_and_worst() -> None:
    assert blend([(1.0, 0.6), (0.0, 0.4)]) == pytest.approx(0.6)
    assert blend([(0.5, 2), (1.0, 2)]) == pytest.approx(0.75)
    with pytest.raises(ValueError, match="weights"):
        blend([])
    with pytest.raises(ValueError, match="weights"):
        blend([(1.0, 2.0), (1.0, -1.0)])
    assert worst(0.4, None, 0.2) == 0.2
    with pytest.raises(ValueError, match="at least one"):
        worst(None)


@pytest.mark.req("R-00.20")
@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (1.0, "pass"),
        (0.80, "pass"),
        (0.7999, "warn"),
        (0.50, "warn"),
        (0.4999, "fail"),
        (0, "fail"),
    ],
)
def test_severity_bands(score: float, expected: str) -> None:
    assert severity_from_score(score).value == expected


def test_grades() -> None:
    scores = [0.90, 0.89, 0.80, 0.65, 0.64, 0.50, 0.49]
    assert [grade_from_score(s) for s in scores] == ["A", "B", "B", "C", "D", "D", "F"]


TWO = Rubric(rubric_version="1.0.0", categories={"quality": 1.0, "target": 3.0})


@pytest.mark.req("R-00.21")
def test_category_score_uses_check_weights_and_skips_unscored() -> None:
    rubric = Rubric(rubric_version="1.0.0", categories={"quality": 1.0}, checks={"quality.b": 3.0})
    results = [
        res(1.0, check_id="quality.a", confidence=1.0),
        res(0.6, check_id="quality.b", confidence=0.5),
        res(None, check_id="quality.c"),
        res(None, check_id="quality.d", severity=Severity.SKIPPED, confidence=0.0),
    ]
    categories, overall = aggregate(results, rubric, 4)
    assert categories["quality"].score == pytest.approx((1.0 + 3 * 0.6) / 4)
    assert categories["quality"].confidence == pytest.approx((1.0 + 3 * 0.5) / 4)
    assert categories["quality"].n_checks == 2
    assert overall.score == pytest.approx(0.7)
    assert (overall.grade, overall.verdict.value) == ("C", "CAUTION")


@pytest.mark.req("R-00.21")
def test_overall_renormalises_and_confidence_shows_what_is_missing() -> None:
    both, overall = aggregate([res(0.8), res(0.4, "target", "target.a")], TWO, 2)
    assert both["target"].weight == 3.0
    assert overall.score == pytest.approx(0.5)
    assert overall.confidence == pytest.approx(1.0)

    one, overall = aggregate([res(0.8)], TWO, 1)
    assert one["target"].score is None
    assert overall.score == pytest.approx(0.8)
    assert overall.confidence == pytest.approx(0.25)
    assert overall.verdict.value == "GO"


@pytest.mark.req("R-00.21")
def test_category_outside_the_rubric_is_reported_but_has_no_effect() -> None:
    categories, overall = aggregate([res(0.9), res(0.0, "text", "text.a")], TWO, 2)
    assert (categories["text"].score, categories["text"].weight) == (0.0, 0.0)
    assert overall.score == pytest.approx(0.9)


@pytest.mark.req("R-00.21")
def test_blocking_failure_caps_the_score() -> None:
    results = [res(0.1, check_id="quality.b", blocking=True), *[res(1.0)] * 20]
    _, overall = aggregate(results, DEFAULT_RUBRIC, 21)
    assert overall.score == 0.49
    assert (overall.grade, overall.verdict.value) == ("F", "NO-GO")
    assert overall.blocking_failures == ["quality.b"]

    _, low = aggregate([res(0.1, blocking=True)], DEFAULT_RUBRIC, 1)
    assert low.score == pytest.approx(0.1)  # a cap, not a floor

    _, fine = aggregate([res(0.9, blocking=True)], DEFAULT_RUBRIC, 1)
    assert (fine.verdict.value, fine.blocking_failures) == ("GO", [])


@pytest.mark.req("R-00.21")
def test_incomplete_needs_more_than_a_quarter_of_errors() -> None:
    error = res(None, severity=Severity.ERROR, confidence=0.0)
    _, quarter = aggregate([error, *[res(1.0)] * 3], DEFAULT_RUBRIC, 4)
    assert quarter.verdict.value == "GO"
    _, more = aggregate([error, *[res(1.0)] * 2], DEFAULT_RUBRIC, 3)
    assert (more.verdict.value, more.grade, more.score) == ("INCOMPLETE", None, 1.0)


@pytest.mark.req("R-00.21")
def test_nothing_scored_is_incomplete() -> None:
    _, overall = aggregate([res(None)], DEFAULT_RUBRIC, 1)
    assert (overall.score, overall.grade, overall.verdict.value) == (None, None, "INCOMPLETE")
    assert overall.confidence == 0.0


@pytest.mark.req("R-00.21")
def test_verdict_boundaries() -> None:
    verdicts = [
        aggregate([res(s)], DEFAULT_RUBRIC, 1)[1].verdict.value for s in (0.8, 0.79, 0.5, 0.49)
    ]
    assert verdicts == ["GO", "CAUTION", "CAUTION", "NO-GO"]


@pytest.mark.req("R-00.21")
def test_one_very_low_check_keeps_the_verdict_from_go() -> None:
    good = [res(1.0, check_id=f"quality.{c}") for c in "abcdefgh"]

    def verdict(low: CheckResult, rubric: Rubric = DEFAULT_RUBRIC) -> tuple[str, list[str]]:
        overall = aggregate([*good, low], rubric, 9)[1]
        assert overall.score is not None
        return overall.verdict.value, overall.held_back_by

    assert verdict(res(0.30, check_id="quality.low")) == ("GO", [])
    assert verdict(res(0.29, check_id="quality.low")) == ("CAUTION", ["quality.low"])
    # A check without weight in the overall score can't change the verdict.
    assert verdict(res(0.0, category="other", check_id="meta.low")) == ("GO", [])
    off = DEFAULT_RUBRIC.model_copy(update={"checks": {"quality.low": 0.0}})
    assert verdict(res(0.0, check_id="quality.low"), off) == ("GO", [])

    # A check that its spec stops at a warning can't either (proposal 0035).
    def capped(severity: Severity) -> tuple[str, list[str]]:
        low = res(0.0, check_id="quality.low", severity=severity)
        overall = aggregate([*good, low], DEFAULT_RUBRIC, 9, warns_only={"quality.low"})[1]
        return overall.verdict.value, overall.held_back_by

    assert capped(Severity.WARN) == ("GO", [])
    assert capped(Severity.FAIL) == ("CAUTION", ["quality.low"])  # it may fail for some tasks
    # Any other check holds a GO back with a warning too, such as leakage suspects.
    warned = res(0.0, check_id="quality.low", severity=Severity.WARN)
    assert verdict(warned) == ("CAUTION", ["quality.low"])


def test_held_back_is_only_for_verdicts_that_would_be_go() -> None:
    overall = aggregate([res(0.2, check_id="quality.a"), res(1.0)], DEFAULT_RUBRIC, 2)[1]
    assert (overall.verdict.value, overall.held_back_by) == ("CAUTION", [])
