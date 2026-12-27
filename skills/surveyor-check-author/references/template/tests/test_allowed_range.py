"""The three tests every check needs: it finds the flaw, it stays quiet, and it falls steadily."""

from __future__ import annotations

import pandas as pd

import surveyor
import team_checks  # noqa: F401  (registers the check)
from surveyor.testing import assert_detects, assert_monotone, assert_no_false_alarm, synth

CHECK = "quality.allowed_range"
CONFIG = {"enabled": [CHECK], "checks": {CHECK: {"limits": {"x0": [-10.0, 10.0]}}}}


def clean() -> pd.DataFrame:
    table, _target = synth.make_tabular(n=1000, seed=1)
    return table


def flawed(share: float) -> pd.DataFrame:
    """The clean table with ``share`` of the rows moved outside the limits of one column."""
    table = clean()
    n = round(share * len(table))
    table.loc[table.index[:n], "x0"] = 1000.0
    return table


def test_it_finds_the_planted_flaw() -> None:
    assert_detects(CHECK, clean(), flawed(0.10), config=CONFIG)


def test_it_stays_quiet_on_clean_data() -> None:
    assert_no_false_alarm(CHECK, clean(), config=CONFIG)


def test_the_score_falls_as_the_flaw_grows() -> None:
    assert_monotone(CHECK, [flawed(s) for s in (0.0, 0.01, 0.02, 0.03, 0.04)], config=CONFIG)


def test_the_evidence_holds_counts_and_names_only() -> None:
    result = surveyor.survey(flawed(0.10), task="any", config=CONFIG).results[0]
    assert set(result.evidence) == {"share_outside", "n_outside", "columns"}
    assert result.evidence["columns"] == [
        {"name": "x0", "low": -10.0, "high": 10.0, "n_outside": 100}
    ]


def test_two_runs_give_the_same_result() -> None:
    first, second = (surveyor.survey(flawed(0.02), task="any", config=CONFIG) for _ in range(2))
    assert first.results[0].score == second.results[0].score
