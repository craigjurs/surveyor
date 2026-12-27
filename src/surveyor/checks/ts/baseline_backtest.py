"""ts.baseline_backtest: how well do the simplest forecasts do?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks.ts._shared import (
    FORECASTING,
    REQUIRES,
    TOO_FEW_TIMES,
    preparation_note,
    prepared,
    score_series,
)
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import backtest, possible_folds

MIN_FOLDS = 2
NAMES = {"naive": "naive", "seasonal_naive": "seasonal naive", "drift": "drift"}


@register_check
class BaselineBacktest(Check):
    id = "ts.baseline_backtest"
    version = "1.0.0"
    investigate = ("forecast-readiness",)
    category = "temporal"
    title = "Simple forecasts, tested on the past"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Makes three very simple forecasts at several points of the past and compares "
        "each with what happened next: the last value repeated, the value of one season ago, "
        "and the last value plus the average rise. The error is the MASE: 1 means as wrong as "
        "a one-step guess inside the history.",
        why="These forecasts cost nothing. Any model you build has to beat them, and how well "
        "they do says how hard the series is at this horizon.",
        bad_means="Even the best simple forecast is far off at this horizon: the series is "
        "hard to forecast that far ahead.",
        analogy="Before you hire a weather forecaster, see how often 'tomorrow will be like "
        "today' is right. That is the bar to clear.",
        learn_more=["mase-and-baselines", "rolling-origin-backtest", "forecasting-good-practice"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        m, h = panel.m, panel.horizon
        wanted = ctx.config.timeseries.backtest_folds
        items: list[Any] = []
        found: list[dict[str, Any]] = []
        for item in prepared(ctx):
            folds = min(wanted, possible_folds(len(item.y), m, h))
            if folds < MIN_FOLDS:
                continue
            models = backtest(item.y, m, h, folds)
            best = min(models, key=lambda name: models[name]["mase"])
            items.append(item)
            found.append(
                {
                    "best_baseline": best,
                    "best_mase": models[best]["mase"],
                    "n_folds": folds,
                    "models": models,
                }
            )
        if not found:
            return self.skip(
                f"fewer than {MIN_FOLDS} test forecasts are possible: see `ts.history`"
            )
        scores = [ramp(f["best_mase"], good=0.8, bad=1.5) for f in found]
        brief = [{k: f[k] for k in ("best_baseline", "best_mase")} for f in found]
        if panel.is_panel:
            score, spread = score_series(ctx, panel, scores, brief)
            spread["n_series_scored"] = len(found)
            typical = found[int(np.argsort(scores, kind="stable")[len(scores) // 2])]
        else:
            score, spread, typical = scores[0], {}, found[0]
        evidence: dict[str, Any] = {
            **typical,
            **spread,
            **preparation_note(panel, items),
            **panel.evidence(),
        }
        best, mase = typical["best_baseline"], typical["best_mase"]
        of = "For a typical series the" if panel.is_panel else "The"
        summary = (
            f"{of} best simple forecast, {NAMES[best]}, has a MASE of {mase:.2f} at a horizon "
            f"of {h} over {typical['n_folds']} test forecasts. A model has to do better."
        )
        advice = [f"Use the {NAMES[best]} forecast as the bar for every model you build."]
        if score < self._warn_at:
            advice.append(
                "The simple forecasts are far off at this horizon. Ask whether a shorter "
                "horizon would do, and look for outside drivers of the series."
            )
        advice += [
            "Test every model the way this check did: forecast from several past dates with "
            "only what was known then, and compare with what came after. Never split the rows "
            "at random. Score with MASE, not with a percentage error.",
            "Keep the simple forecasts in every comparison, try the average of two or three "
            "different models, and give a range with each forecast, not one number. Don't "
            "tune a model on the same test periods you judge it on.",
        ]
        return self.result(
            score=score, confidence=0.75, summary=summary, evidence=evidence, recommendations=advice
        )
