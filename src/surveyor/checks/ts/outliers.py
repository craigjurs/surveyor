"""ts.outliers: values that stand apart from the rest of the series."""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.ts._shared import (
    FORECASTING,
    REQUIRES,
    TOO_FEW_TIMES,
    draws_values,
    preparation_note,
    prepared,
    score_series,
    steps_label,
    thinned,
)
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import FENCE_IN_SD, unusual_values

MIN_POINTS = 20
GOOD_SHARE = 0.005
BAD_SHARE = 0.05
DATES_SHOWN = 5


@register_check
class Outliers(Check):
    id = "ts.outliers"
    version = "1.0.0"
    investigate = ("series-outlier-review",)
    category = "temporal"
    title = "Unusual values in the series"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Takes the season and the level out of the series and looks at what is left. A "
        f"value further out than {FENCE_IN_SD:.1f} times the usual noise from one step to the "
        "next counts as unusual. The check counts them, says whether they spike up or down, "
        "and whether any are recent.",
        why="A few spikes can pull a model, its error measure and even the simple forecasts "
        "it is compared with. A series with many of them is less steady than its average "
        "suggests, and a forecast for it deserves a wider range.",
        bad_means="More than 1 value in 20 stands apart from its neighbours: the series is "
        "jumpy, or the data has errors in it.",
        analogy="A bathroom scale that now and then shows 20 kilos more. You would not plan "
        "a diet around those readings, and you would want to know whether the scale or the "
        "floor is at fault.",
        learn_more=["time-series-outliers", "stl-decomposition"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        m = panel.m
        shortest = max(MIN_POINTS, 2 * m)
        items = [p for p in prepared(ctx) if len(p.y) >= shortest and np.ptp(p.y) > 0]
        if not items:
            return self.skip(f"needs {shortest} observations in a row that are not all equal")
        recent_window = max(panel.horizon, m)
        found = []
        for item in items:
            marks = unusual_values(item.y, m)
            at = marks["positions"]
            found.append(
                {
                    **marks,
                    "n": len(item.y),
                    "n_outliers": len(at),
                    "share": len(at) / len(item.y),
                    "recent": int((at >= len(item.y) - recent_window).sum()),
                }
            )
        scores = [ramp(f["share"], good=GOOD_SHARE, bad=BAD_SHARE) for f in found]
        brief = [{"outlier_share": f["share"], "n_outliers": f["n_outliers"]} for f in found]
        score, spread = score_series(ctx, panel, scores, brief)
        worst = int(np.argmin(scores))
        shown, item = found[worst], items[worst]
        largest = np.argsort(-shown["size"][shown["positions"]], kind="stable")[:DATES_SHOWN]
        dates = [
            panel.when(item.series, item.stretch.start + int(p))
            for p in sorted(shown["positions"][largest])
        ]
        total = sum(f["n_outliers"] for f in found)
        points = sum(f["n"] for f in found)
        evidence: dict[str, Any] = {
            "outlier_share": total / points,
            "n_outliers": total,
            "n_points": points,
            "n_above": sum(f["n_above"] for f in found),
            "n_below": sum(f["n_below"] for f in found),
            "recent_outliers": sum(f["recent"] for f in found),
            "recent_window": recent_window,
            "largest_outlier_dates": dates,
            "largest_size": float(shown["size"].max()) if shown["n_outliers"] else 0.0,
            "fence_in_noise_sd": FENCE_IN_SD,
            "noise_from": shown["rule"],
            "level_window": shown["window"],
            "season_removed_by": shown["season_removed_by"],
            **spread,
            **preparation_note(panel, items),
            **panel.evidence(),
        }
        if panel.is_panel:
            with_any = sum(f["n_outliers"] > 0 for f in found)
            evidence["series_with_outliers"] = with_any
            evidence["largest_outlier_dates_of"] = panel.name(
                item.series, ctx.config.privacy.show_series_ids
            )
            summary = (
                f"{with_any:,} of {len(found):,} series hold unusual values: "
                f"{count(total, 'value')} in all, {percent(total / points)} of the points."
            )
        elif not total:
            summary = "No unusual values found."
        else:
            direction = (
                "all above the usual range"
                if not evidence["n_below"]
                else "all below the usual range"
                if not evidence["n_above"]
                else f"{evidence['n_above']:,} above and {evidence['n_below']:,} below the "
                "usual range"
            )
            summary = (
                f"{count(total, 'unusual value')} ({percent(total / points)} of the points), "
                f"{direction}. The largest: {', '.join(dates)}."
            )
        if draws_values(ctx, panel) and total:
            steps, values = thinned(item.y)
            at = shown["positions"]
            evidence["_figures"] = [
                {
                    "title": "The series, with its unusual values marked",
                    "kind": "scatter",
                    "data": {
                        "x_label": steps_label(panel, item),
                        "y_label": "Value",
                        "series": [
                            {"name": "Series", "x": steps, "y": values, "size": [5] * len(steps)},
                            {
                                "name": "Unusual value",
                                "x": [int(p) for p in at],
                                "y": [float(item.y[p]) for p in at],
                                "size": [46] * len(at),
                            },
                        ],
                    },
                }
            ]
        advice = []
        if total:
            advice.append(
                "Look up what happened at each date: a promotion, a holiday, a stock-out, a "
                "typing error or a fault in the system. Keep real events and tell the model "
                "about them with a feature. Correct or remove errors."
            )
        if score < self._pass_at:
            advice.append(
                "Don't delete unusual values without knowing their cause. For training, try "
                "capping them or a loss that large errors pull less (such as Huber), and "
                "score the forecasts with and without those periods. Give a range with every "
                "forecast: this series jumps."
            )
        if evidence["recent_outliers"]:
            advice.append(
                f"{count(evidence['recent_outliers'], 'unusual value')} in the most recent "
                f"{recent_window} steps: tests on those periods will make every model look "
                "worse than it is, and a naive forecast will repeat the spike."
            )
        return self.result(score=score, summary=summary, evidence=evidence, recommendations=advice)
