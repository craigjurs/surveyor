from __future__ import annotations

import logging
from typing import Any

import pandas as pd
import pytest

from surveyor import survey
from surveyor.core.check import Check, CheckResult
from surveyor.core.registry import get_registry
from surveyor.core.task import TaskType
from surveyor.testing.synth import make_tabular
from tests.conftest import make_check


def by_id(report: Any) -> dict[str, CheckResult]:
    return {r.check_id: r for r in report.results}


def _raise(message: str) -> Any:
    def run(self: Check, ctx: Any) -> CheckResult:
        raise ValueError(message)

    return run


@pytest.mark.req("R-00.9")
def test_result_helper_fills_the_contract(small: pd.DataFrame) -> None:
    make_check(
        lambda self, ctx: self.result(score=1.7, summary="s", evidence={"a": 1}, confidence=0.5),
        title="T",
        investigate=("play",),
    )
    r = by_id(survey(small))["quality.fake"]
    assert (r.score, r.severity.value, r.confidence) == (1.0, "pass", 0.5)
    assert (r.check_version, r.category, r.title) == ("1.0.0", "quality", "T")


@pytest.mark.req("R-00.38")
def test_investigate_is_copied_and_defaults_to_empty(small: pd.DataFrame) -> None:
    make_check(id="quality.a", investigate=("missing-data",))
    make_check(id="quality.b")
    results = by_id(survey(small))
    assert results["quality.a"].investigate == ["missing-data"]
    assert results["quality.b"].investigate == []


@pytest.mark.req("R-00.12")
def test_skipped_checks_say_why(small: pd.DataFrame) -> None:
    make_check(id="ts.a", category="temporal", applies_to=frozenset({TaskType.FORECASTING}))
    make_check(id="target.a", category="target", requires=frozenset({"target", "numeric>=99"}))
    results = by_id(survey(small))
    assert results["ts.a"].skipped_reason == "does not apply to task 'any'"
    assert results["target.a"].skipped_reason == "needs numeric>=99, a target column"
    assert {results[i].severity.value for i in ("ts.a", "target.a")} == {"skipped"}


@pytest.mark.req("R-00.12")
def test_enabled_and_disabled(small: pd.DataFrame) -> None:
    make_check()
    assert list(by_id(survey(small, config={"enabled": ["quality.fake"]}))) == ["quality.fake"]
    rest = by_id(survey(small, config={"disabled": ["quality.fake"]}))
    assert "quality.size" in rest
    assert "quality.fake" not in rest


@pytest.mark.req("R-00.13", "R-00.19")
def test_an_exception_becomes_an_error_result(
    small: pd.DataFrame, caplog: pytest.LogCaptureFixture
) -> None:
    make_check(_raise("boom"), id="quality.a")
    make_check(id="quality.b")
    with caplog.at_level(logging.DEBUG, logger="surveyor"):
        results = by_id(survey(small))
    assert results["quality.a"].error == "ValueError: boom"
    assert (results["quality.a"].score, results["quality.a"].severity.value) == (None, "error")
    assert "Traceback" not in results["quality.a"].model_dump_json()
    assert results["quality.b"].score == 1.0
    [trace] = [r for r in caplog.records if "File " in r.getMessage()]
    assert trace.levelno == logging.DEBUG


@pytest.mark.req("R-00.13", "R-00.23")
def test_error_results_and_logs_hold_no_cell_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    df = pd.DataFrame({"name": ["Jane Doe", "John Roe"]})
    make_check(lambda self, ctx: ctx.data["name"].astype(float))
    with caplog.at_level(logging.DEBUG, logger="surveyor"):
        result = by_id(survey(df))["quality.fake"]
    assert result.error == "ValueError: could not convert string to float: '<redacted>'"
    assert "Jane" not in caplog.text

    raw = by_id(survey(df, config={"privacy": {"redact_errors": False}}))["quality.fake"]
    assert "Jane Doe" in str(raw.error)


@pytest.mark.req("R-00.13")
@pytest.mark.parametrize(
    ("run", "message"),
    [
        (lambda self, ctx: None, "not a CheckResult"),
        (
            lambda self, ctx: self.result(score=float("nan"), summary="", evidence={}),
            "not a number",
        ),
        (
            lambda self, ctx: self.result(score=0.0, summary="", evidence={}, blocking=True),
            "not a blocking check",
        ),
        (
            lambda self, ctx: self.result(score=0.0, summary="", evidence={}).model_copy(
                update={"blocking": True}
            ),
            "cannot block",
        ),
        (
            lambda self, ctx: self.result(score=0.0, summary="", evidence={}).model_copy(
                update={"check_id": "quality.other"}
            ),
            "different check",
        ),
    ],
)
def test_broken_results_become_errors(small: pd.DataFrame, run: Any, message: str) -> None:
    make_check(run)
    assert message in str(by_id(survey(small))["quality.fake"].error)


@pytest.mark.req("R-00.13")
def test_awkward_exceptions_do_not_stop_the_survey(small: pd.DataFrame) -> None:
    class Unreadable(Exception):
        def __str__(self) -> str:
            raise RuntimeError("no message")

    def unreadable(self: Check, ctx: Any) -> CheckResult:
        raise Unreadable

    make_check(unreadable, id="quality.a")
    make_check(_raise(f"{10**30} is too big"), id="quality.b")
    results = by_id(survey(small))
    assert results["quality.a"].error == "Unreadable: (message not available)"
    assert results["quality.b"].error == f"ValueError: {10**30} is too big"


@pytest.mark.req("R-00.13")
def test_a_broken_constructor_becomes_an_error(small: pd.DataFrame) -> None:
    def init(self: Check) -> None:
        raise RuntimeError("no")

    make_check(__init__=init)
    assert by_id(survey(small))["quality.fake"].error == "RuntimeError: no"


def test_a_blocking_check_may_return_a_result_that_does_not_block(small: pd.DataFrame) -> None:
    def run(self: Check, ctx: Any) -> CheckResult:
        return self.result(score=0.0, summary="", evidence={}, blocking=False)

    make_check(run, blocking=True)
    assert survey(small, config={"enabled": ["quality.fake"]}).overall.blocking_failures == []


@pytest.mark.req("R-00.14")
def test_run_time_is_recorded(small: pd.DataFrame) -> None:
    assert all(r.runtime_s > 0 for r in survey(small).results)


@pytest.mark.req("R-00.15", "R-00.16")
def test_callbacks_fire_in_run_order(small: pd.DataFrame) -> None:
    make_check(id="ts.a", category="temporal", requires=frozenset({"time"}))
    make_check(_raise("x"), id="target.a", category="target")
    events: list[str] = []
    survey(
        small,
        config={"enabled": ["quality.size", "target.a", "ts.a"]},
        on_check_start=lambda check_id: events.append(f"start {check_id}"),
        on_check_end=lambda result: events.append(f"end {result.check_id}"),
    )
    ids = ["quality.size", "target.a", "ts.a"]
    assert events == [f"{edge} {i}" for i in ids for edge in ("start", "end")]


@pytest.mark.req("R-00.20")
def test_severity_bands_come_from_the_configuration(small: pd.DataFrame) -> None:
    make_check(lambda self, ctx: self.result(score=0.85, summary="", evidence={}))
    strict = survey(small, config={"pass_at": 0.9, "warn_at": 0.6})
    assert by_id(strict)["quality.fake"].severity.value == "warn"


@pytest.mark.req("R-00.20")
def test_info_results_have_no_score(small: pd.DataFrame) -> None:
    make_check(lambda self, ctx: self.info(summary="s", evidence={}))
    result = by_id(survey(small))["quality.fake"]
    assert (result.score, result.severity.value) == (None, "info")


@pytest.mark.req("R-00.9")
def test_built_in_checks_leave_the_data_alone() -> None:
    df, _ = make_tabular(n=200)
    before = df.copy(deep=True)
    survey(df)
    pd.testing.assert_frame_equal(df, before)


@pytest.mark.req("R-00.8")
def test_built_in_checks_are_complete() -> None:
    for cls in get_registry():
        assert cls.explanation.learn_more, cls.id
