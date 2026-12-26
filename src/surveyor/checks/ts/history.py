"""ts.history: is there enough history for the horizon?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.ts._shared import FORECASTING, REQUIRES, TOO_FEW_TIMES, score_series
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import min_train, possible_folds

UNTESTABLE = 0.20
"""The most a series can score when not one test forecast fits into it. It is below the 0.30
under which a check holds the verdict back from GO."""


@register_check
class History(Check):
    id = "ts.history"
    version = "1.1.0"
    investigate = ("forecast-readiness",)
    category = "temporal"
    title = "Length of the history"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Compares the number of observations with three needs: full seasons to learn the "
        "seasonal pattern from, forecast origins to test a model on, and history that is many "
        "times the horizon.",
        why="A model can't learn a yearly pattern from one year, and one test forecast says "
        "little about how good the model is.",
        bad_means="The history is short for this horizon. A model can be fitted, and you "
        "can't find out how good it is.",
        analogy="To know how a friend spends December you need to have seen a few Decembers, "
        "not one.",
        learn_more=[
            "rolling-origin-backtest",
            "frequency-and-seasonality",
            "forecasting-good-practice",
        ],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        m, h = panel.m, panel.horizon
        wanted = ctx.config.timeseries.backtest_folds
        needed = min_train(m, h)
        found: list[dict[str, Any]] = []
        for series in panel.picked():
            n_obs = series.n_obs
            found.append(
                {
                    "n_obs": n_obs,
                    "complete_seasons": n_obs / m,
                    "backtest_folds": possible_folds(n_obs, m, h),
                    "history_to_horizon": n_obs / h,
                }
            )
        scores = [_score(f, m, wanted) for f in found]
        score, spread = score_series(ctx, panel, scores, found)
        typical = found[int(np.argsort(scores, kind="stable")[len(scores) // 2])]
        evidence: dict[str, Any] = {
            **typical,
            "min_train": needed,
            "folds_wanted": wanted,
            **spread,
            **panel.evidence(),
        }
        advice = []
        if panel.is_panel:
            lengths = np.array([s.n_obs for s in panel.series])
            cold = float((lengths < needed).mean())
            evidence["cold_start_share"] = cold
            evidence["n_cold_start_series"] = int((lengths < needed).sum())
            summary = (
                f"A typical series has {count(typical['n_obs'], 'observation')}. "
                f"{percent(cold)} of the {len(lengths):,} series have fewer than the {needed} "
                "that one test forecast needs."
            )
            if cold > 0:
                advice.append(
                    "Short series can't be tested on their own. Train one model on all series "
                    "together, or forecast the short ones from similar series."
                )
        else:
            seasons = "" if m == 1 else f"{typical['complete_seasons']:.1f} seasons of {m}, "
            summary = (
                f"{count(typical['n_obs'], 'observation')}: {seasons}"
                f"{typical['history_to_horizon']:.0f} times the horizon of {h}, enough for "
                f"{count(typical['backtest_folds'], 'test forecast')}."
            )
        if typical["backtest_folds"] == 0:
            summary += (
                f" No forecast can be tested: one test needs {needed} observations before "
                f"the {h} that are held back."
            )
        if score < self._pass_at:
            advice.append(
                "Collect a longer history, forecast a shorter horizon, or use a coarser "
                "frequency so that each season has fewer steps."
            )
            advice.append(
                "With a short history, prefer simple methods such as seasonal naive, "
                "exponential smoothing or Theta. A model with many parameters has too little "
                "to learn from, and too few test forecasts to be judged on."
            )
        if panel.is_panel:
            advice.append(
                "With many related series, one model trained on all of them, with lag and "
                "calendar features, usually beats one model per series."
            )
        return self.result(score=score, summary=summary, evidence=evidence, recommendations=advice)


def _score(found: dict[str, Any], m: int, wanted: int) -> float:
    parts = [
        (ramp(found["backtest_folds"], good=wanted, bad=1), 0.35),
        (ramp(found["history_to_horizon"], good=10, bad=3), 0.30),
    ]
    if m > 1:  # without a season there are no seasons to count
        parts.append((ramp(found["complete_seasons"], good=3, bad=1), 0.35))
    score = blend(parts)
    # No forecast can be tested on this series, however many seasons it holds (proposal 0044).
    return min(score, UNTESTABLE) if found["backtest_folds"] == 0 else score
