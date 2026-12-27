"""Folds in time order for the model-based checks (SPEC-05 R-05.20)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.model_selection import TimeSeriesSplit

from surveyor import survey
from surveyor.config import SurveyConfig
from surveyor.core.check import CheckResult, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.rng import make_rng_for
from surveyor.core.task import TaskSpec
from surveyor.models import cv
from surveyor.models.prep import model_data
from surveyor.profile import infer_schema
from surveyor.testing import synth

MODEL_CHECKS = ["target.leakage", "target.learning_curve", "target.signal"]


def dated(task: str = "classification", n: int = 800, seed: int = 0) -> pd.DataFrame:
    """A table with a row for every hour, in a shuffled order."""
    frame = synth.make_tabular(n=n, task=task, signal=2.0, seed=seed)[0]
    frame["when"] = pd.date_range("2024-01-01", periods=n, freq="h")
    return frame.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def context(df: pd.DataFrame, **task: Any) -> SurveyContext:
    settings = SurveyConfig()
    return SurveyContext(
        data=df,
        task=TaskSpec.model_validate(task),
        config=settings,
        schema=infer_schema(df, config=settings),
        rng_for=make_rng_for(settings.seed),
    )


def run(df: pd.DataFrame, checks: list[str], **task: Any) -> dict[str, CheckResult]:
    report = survey(df, task=task, config={"enabled": checks})
    found = {r.check_id: r for r in report.results}
    for check in checks:
        assert found[check].error is None, found[check].error
    return found


@pytest.mark.req("R-05.20")
def test_the_splitter_is_the_one_of_scikit_learn() -> None:
    time = np.arange(100.0)
    splits, gap = cv.forward_splits(time, n_folds=5, gap=0)
    theirs = list(TimeSeriesSplit(n_splits=5).split(time))
    assert gap == 0
    assert len(splits) == 5
    for (train, test), (their_train, their_test) in zip(splits, theirs, strict=True):
        assert train.tolist() == their_train.tolist()
        assert test.tolist() == their_test.tolist()


@pytest.mark.req("R-05.20")
@pytest.mark.parametrize("gap", [0, 7])
def test_no_held_out_time_is_before_a_training_time(gap: int) -> None:
    rng = np.random.default_rng(0)
    time = rng.integers(0, 200, 1000).astype(np.float64)  # many rows share a time, any order
    time[::50] = np.nan
    splits, used = cv.forward_splits(time, n_folds=5, gap=gap)
    assert used == gap
    moments = np.unique(time[np.isfinite(time)])
    for train, test in splits:
        assert np.isfinite(time[train]).all()
        assert np.isfinite(time[test]).all()
        assert time[train].max() < time[test].min()
        between = ((moments > time[train].max()) & (moments < time[test].min())).sum()
        assert between == gap  # that many distinct times are left out
    held = np.concatenate([test for _, test in splits])
    assert len(held) == len(set(held.tolist()))  # a row is held out once at most


@pytest.mark.req("R-05.20")
def test_few_times_give_fewer_folds_and_then_no_gap() -> None:
    splits, gap = cv.forward_splits(np.arange(4.0), n_folds=5, gap=0)
    assert (len(splits), gap) == (3, 0)
    splits, gap = cv.forward_splits(np.arange(6.0), n_folds=5, gap=10)
    assert (len(splits), gap) == (5, 0)
    assert cv.forward_splits(np.zeros(50), n_folds=5, gap=0) == ([], 0)


@pytest.mark.req("R-05.20")
@pytest.mark.parametrize("task", ["classification", "regression"])
def test_signal_uses_folds_in_time_order_when_a_time_is_set(task: str) -> None:
    frame = dated(task)
    ctx = context(frame, type=task, target="target", time="when")
    data = model_data(ctx)
    assert data.time is not None
    result = cv.signal_cv(ctx)
    assert result.forward
    assert result.gap == 0
    assert len(result.folds()) == 5
    for train, test in result.folds():
        assert data.time[train].max() < data.time[test].min()
    assert (result.fold[result.held_out] >= 0).all()
    assert (result.fold == -1).sum() > 0  # the earliest rows only ever train
    found = run(frame, ["target.signal"], type=task, target="target", time="when")["target.signal"]
    assert found.evidence["cv_scheme"] == "forward_chaining"
    assert found.evidence["cv_gap"] == 0
    assert found.evidence["n_held_out"] == len(result.held_out)
    assert "later than those it learned from" in found.summary
    assert found.score is not None
    assert found.score > 0.6  # the signal does not depend on time, so it is still found


@pytest.mark.req("R-05.20")
def test_without_a_time_the_folds_are_as_before() -> None:
    frame = dated().drop(columns="when")
    ctx = context(frame, type="classification", target="target")
    data = model_data(ctx)
    assert data.time is None
    result = cv.signal_cv(ctx)
    assert not result.forward
    assert (result.fold >= 0).all()
    assert len(result.held_out) == len(frame)
    splits, gap = cv.make_splits(data, 5, 7)
    assert gap == 0
    assert sorted(np.concatenate([test for _, test in splits]).tolist()) == list(range(len(frame)))
    found = run(frame, ["target.signal"], type="classification", target="target")["target.signal"]
    assert "cv_scheme" not in found.evidence


@pytest.mark.req("R-05.20")
def test_the_gap_is_the_horizon() -> None:
    frame = dated("regression")
    task = {"type": "regression", "target": "target", "time": "when", "horizon": 14}
    found = run(frame, MODEL_CHECKS, **task)
    assert found["target.signal"].evidence["cv_gap"] == 14
    assert found["target.leakage"].evidence["cv_gap"] == 14
    assert found["target.leakage"].evidence["cv_scheme"] == "forward_chaining"
    curve = found["target.learning_curve"]
    assert curve.severity is not Severity.SKIPPED
    assert curve.score is not None
    result = cv.signal_cv(context(frame, **task))
    hours = frame["when"].to_numpy()
    for train, test in result.folds():
        assert (hours[test].min() - hours[train].max()) == np.timedelta64(15, "h")


@pytest.mark.req("R-05.20")
def test_the_forecasting_leak_check_scores_single_columns_on_later_rows() -> None:
    frame = synth.make_series(400, "D", 7, 0.0, 1.0)
    frame["copy"] = frame["y"] * 2.0 + 1.0
    task = {"type": "forecasting", "target": "y", "time": "time", "horizon": 14}
    leak = run(frame, ["ts.exogenous_leakage"], **task)["ts.exogenous_leakage"]
    assert leak.evidence["cv_scheme"] == "forward_chaining"
    assert leak.evidence["cv_gap"] == 14
    assert leak.evidence["columns"][0]["same_time_r2"] >= 0.98
    # The checks on a target of a table are not for a forecasting task.
    skipped = run(frame, ["target.signal"], **task)["target.signal"]
    assert skipped.severity is Severity.SKIPPED


@pytest.mark.req("R-05.20")
def test_a_pattern_that_only_holds_inside_one_period_is_not_called_signal() -> None:
    """Every week has its own level, and a column that names the week. Shuffled folds see every
    week while training, so the column looks useful. Folds in time order show that it says
    nothing about a week that has not come yet."""
    rng = np.random.default_rng(0)
    n = 1200
    week = np.repeat(np.arange(n // 40), 40)
    level = rng.normal(0, 3, week.max() + 1)[week]
    frame = pd.DataFrame(
        {
            "when": pd.date_range("2024-01-01", periods=n, freq="h"),
            "week_code": rng.permutation(week.max() + 1)[week].astype(float),
            "target": level + rng.normal(0, 1, n),
        }
    )
    shuffled = run(
        frame.drop(columns="when"), ["target.signal"], type="regression", target="target"
    )
    forward = run(frame, ["target.signal"], type="regression", target="target", time="when")
    assert shuffled["target.signal"].evidence["r2"] > 0.7
    assert forward["target.signal"].evidence["r2"] < 0.2


@pytest.mark.req("R-05.20")
def test_a_copy_of_the_target_still_blocks_with_folds_in_time_order() -> None:
    frame = synth.with_leakage(dated("regression"), "target", kind="copy")
    found = run(frame, ["target.leakage"], type="regression", target="target", time="when")
    leak = found["target.leakage"]
    assert (leak.severity, leak.blocking) == (Severity.FAIL, True)


def test_too_few_times_skip_with_a_reason() -> None:
    frame = dated(n=300)
    frame["when"] = pd.Timestamp("2024-01-01")  # one time for every row
    ctx = context(frame, type="classification", target="target", time="when")
    assert "distinct times" in (cv.why_not(model_data(ctx)) or "")
    found = run(frame, ["target.signal"], type="classification", target="target", time="when")
    assert found["target.signal"].severity is Severity.SKIPPED
