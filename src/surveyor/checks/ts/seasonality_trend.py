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
    Prepared,
    draws_values,
    line_figure,
    preparation_note,
    prepared,
    steps_label,
    thinned,
)
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.timeseries.panel import MIN_TIMES, Panel, build_panel
from surveyor.timeseries.stats import (
    STRONG,
    Decomposition,
    differences_needed,
    has_statsmodels,
    stationarity,
    stl,
)

MIN_POINTS = 20
NEEDS_EXTRA = "needs statsmodels, which did not load: install it with pip install statsmodels"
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
        first_parts = None
        for item in items:
            parts = stl(item.y, m)
            if parts is not None:
                first_parts = first_parts or parts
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
        if draws_values(ctx, panel):
            evidence["_figures"] = self._figures(panel, items[0], first_parts, m)
        result = self.info(summary=". ".join(sentences) + ".", evidence=evidence)
        return result.model_copy(update={"recommendations": advice})

    @staticmethod
    def _figures(
        panel: Panel, item: Prepared, parts: Decomposition | None, m: int
    ) -> list[dict[str, Any]]:
        """The series, and when it could be split, its trend, its season and what is left."""
        x_label = steps_label(panel, item)
        steps, values = thinned(item.y)
        if parts is None:
            return [line_figure("The series", "Value", [("Series", steps, values)], x_label)]
        cycle = [float(parts.seasonal[np.arange(len(item.y)) % m == k].mean()) for k in range(m)]
        cycle_steps, cycle_values = thinned(cycle)
        return [
            line_figure(
                "The series and its trend (STL)",
                "Value",
                [("Series", steps, values), ("Trend", *thinned(parts.trend))],
                x_label,
            ),
            line_figure(
                f"The seasonal pattern: the average effect of each place in the season of {m}",
                "Effect on the value",
                [("Season", cycle_steps, cycle_values)],
                "Place in the season",
            ),
            line_figure(
                "What is left once trend and season are taken out (remainder)",
                "Remainder",
                [("Remainder", *thinned(parts.remainder, how="extreme"))],
                x_label,
            ),
        ]
