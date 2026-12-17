"""Assertions that a check finds a planted flaw and stays quiet on clean data (SPEC-00 4.10)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pandas as pd

from surveyor.api import survey
from surveyor.core.check import CheckResult
from surveyor.core.task import TaskSpec


def assert_detects(
    check_id: str,
    clean_df: pd.DataFrame,
    flawed_df: pd.DataFrame,
    task: str | TaskSpec = "any",
    max_score: float = 0.5,
    **survey_kwargs: Any,
) -> None:
    """The flawed data scores at most ``max_score``, and lower than the clean data."""
    clean = _score(check_id, clean_df, task, survey_kwargs)
    flawed = _score(check_id, flawed_df, task, survey_kwargs)
    if flawed > max_score:
        raise AssertionError(
            f"{check_id} missed the flaw: score {flawed:.3f} is above {max_score} "
            f"(clean data scored {clean:.3f})"
        )
    if flawed >= clean:
        raise AssertionError(
            f"{check_id} does not separate the data: flawed scored {flawed:.3f}, "
            f"clean scored {clean:.3f}"
        )


def assert_no_false_alarm(
    check_id: str,
    clean_df: pd.DataFrame,
    task: str | TaskSpec = "any",
    min_score: float = 0.8,
    **survey_kwargs: Any,
) -> None:
    """Clean data scores at least ``min_score``."""
    score = _score(check_id, clean_df, task, survey_kwargs)
    if score < min_score:
        raise AssertionError(
            f"{check_id} raised a false alarm: score {score:.3f} is below {min_score}"
        )


def assert_monotone(
    check_id: str,
    ladder: Sequence[pd.DataFrame],
    task: str | TaskSpec = "any",
    min_spearman: float = 0.9,
    **survey_kwargs: Any,
) -> None:
    """The score falls as the flaw grows: Spearman(position, score) <= -``min_spearman``."""
    scores = [_score(check_id, df, task, survey_kwargs) for df in ladder]
    rho = ladder_correlation(scores)
    if not rho <= -min_spearman:
        shown = ", ".join(f"{s:.3f}" for s in scores)
        raise AssertionError(
            f"{check_id} does not fall steadily: Spearman {rho:.3f} is above "
            f"{-min_spearman} (scores {shown})"
        )


def ladder_correlation(scores: Sequence[float]) -> float:
    """Spearman correlation between ladder position and score; 0.0 when the score never moves."""
    if len(scores) < 3:
        raise ValueError("a ladder needs at least 3 steps")
    if len(set(scores)) == 1:
        return 0.0
    position = pd.Series(range(len(scores)), dtype="float64")
    # Rounded, so that a correlation of exactly -0.9 meets a limit of -0.9.
    return round(float(position.corr(pd.Series(scores, dtype="float64").rank())), 12)


def _score(
    check_id: str, df: pd.DataFrame, task: str | TaskSpec, survey_kwargs: dict[str, Any]
) -> float:
    kwargs = {"config": {"enabled": [check_id]}, **survey_kwargs}
    result = _find(check_id, survey(df, task=task, **kwargs).results)
    if result.score is None:
        why = result.error or result.skipped_reason or result.summary
        raise AssertionError(f"{check_id} gave no score ({result.severity.value}): {why}")
    return result.score


def _find(check_id: str, results: Sequence[CheckResult]) -> CheckResult:
    for result in results:
        if result.check_id == check_id:
            return result
    raise AssertionError(f"{check_id} did not run")
