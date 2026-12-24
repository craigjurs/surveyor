"""ts.seasonality_trend: how strong are the season and the trend, and is the level steady?"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from surveyor.checks._common import percent
from surveyor.checks.ts._shared import (
    FORECASTING,
    REQUIRES,
    TOO_FEW_TIMES,
    preparation_note,
    prepared,
)
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import (
    STRONG,
    differences_needed,
    has_statsmodels,
    stationarity,
    stl,
)

MIN_POINTS = 20
NEEDS_EXTRA = "needs statsmodels: install it with pip install 'data-surveyor[ts]'"
READINGS = {
    "stationary": "the level is steady: both tests agree",
    "difference": "the level wanders: both tests say to model the changes, not the values",
    "trend_stationary": "the series moves steadily around a trend line",
    "unclear": "the two tests disagree on whether the level is steady",
}


@register_check
class SeasonalityTrend(Check):
    id = "ts.seasonality_trend"
    version = "1.0.0"
    investigate = ("forecast-readiness",)
    category = "temporal"
    title = "Season, trend and steadiness"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Splits the series into a trend, a pattern that repeats every season and what is "
        "left over, and measures how strong the first two are. Two tests then ask whether the "
        "level of the series is steady or wanders.",
        why="These answers choose the kind of model: one with a season, one with a trend, or "
        "one that works on the changes from step to step.",
        bad_means="Nothing here is bad. This check describes the series and gives no score.",
        analogy="Sales of ice cream: more every year (trend), more every summer (season), and "
        "a hot weekend now and then (the rest).",
        learn_more=["stl-decomposition", "stationarity-adf-kpss", "frequency-and-seasonality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        if not has_statsmodels():
            return self.skip(NEEDS_EXTRA)
        items = [p for p in prepared(ctx) if len(p.y) >= MIN_POINTS and np.ptp(p.y) > 0]
        if not items:
            return self.skip(f"needs {MIN_POINTS} observations in a row that are not all equal")
        m = panel.m
        trend, season, readings, orders = [], [], [], []
        for item in items:
            parts = stl(item.y, m)
            if parts is not None:
                trend.append(parts.trend_strength)
                season.append(parts.seasonal_strength)
            readings.append(stationarity(item.y)["reading"])
            orders.append(differences_needed(item.y))
        counts = Counter(readings)
        reading = counts.most_common(1)[0][0]
        order = int(np.median(orders))
        evidence: dict[str, Any] = {
            "stationarity": reading,
            "suggested_differences": order,
            "n_series_described": len(items),
            **preparation_note(panel, items),
            **panel.evidence(),
        }
        if not panel.is_panel:
            evidence.update(stationarity(items[0].y))
            evidence.pop("reading")
        else:
            evidence["stationarity_shares"] = {k: v / len(items) for k, v in counts.items()}
        sentences, advice = [], []
        if trend:
            f_t, f_s = float(np.median(trend)), float(np.median(season))
            evidence.update(trend_strength=f_t, seasonal_strength=f_s, decomposed_series=len(trend))
            sentences.append(
                f"Season strength {f_s:.2f} and trend strength {f_t:.2f}, where 1 is the strongest"
            )
            if f_s > STRONG:
                advice.append(
                    f"The season of {m} is strong: use a model with a seasonal part, and "
                    "compare it with the seasonal naive forecast."
                )
            if f_t > STRONG:
                advice.append(
                    "The trend is strong: use a model that can follow a trend. Trees can't "
                    "forecast beyond the values they have seen unless you difference the target."
                )
        elif m > 1:
            sentences.append(f"Too short for a split into season and trend (under {2 * m} points)")
        else:
            sentences.append("No season to split off")
        share = f" in {percent(counts[reading] / len(items))} of the series" * panel.is_panel
        sentences.append(READINGS[reading][0].upper() + READINGS[reading][1:] + share)
        if len(panel.seasons) > 1:
            longer = ", ".join(str(s) for s in panel.seasons if s != m)
            advice.append(
                f"This frequency can carry more than one season ({m} and {longer} steps). "
                "Compare a model for several seasons, such as MSTL or TBATS, or one with "
                "calendar features, against a model for a single season."
            )
        if order:
            advice.append(
                f"Difference the series {'once' if order == 1 else 'twice'} for models that "
                "need a steady level, such as ARIMA without its own differencing."
            )
        result = self.info(summary=". ".join(sentences) + ".", evidence=evidence)
        return result.model_copy(update={"recommendations": advice})
