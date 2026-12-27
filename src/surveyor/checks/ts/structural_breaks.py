"""ts.structural_breaks: did the level of the series jump?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count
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
from surveyor.timeseries.stats import (
    MIN_SEGMENT,
    mean_breaks,
    noise_variance,
    steady_slope,
    without_season,
)


@register_check
class StructuralBreaks(Check):
    id = "ts.structural_breaks"
    version = "1.0.0"
    investigate = ("break-review",)
    category = "temporal"
    title = "Changes of level"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Takes the season and the average slope out of the series and looks for moments "
        "where its level "
        "changes: the average before and after differ by more than noise explains. It then "
        "measures how long the series has been at its present level.",
        why="A model learns from the whole history. If the series changed its ways not long "
        "ago, most of that history describes a world that is gone.",
        bad_means="The last change of level is recent: less than three seasons of history "
        "describe the series as it is now.",
        analogy="A shop that moved to a busier street last month. Years of sales from the old "
        "address say little about next month.",
        learn_more=["structural-breaks"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        m = panel.m
        shortest = max(m, MIN_SEGMENT)
        items = [p for p in prepared(ctx) if len(p.y) >= 2 * shortest]
        if not items:
            return self.skip(f"needs {2 * shortest} observations in a row")
        found: list[dict[str, Any]] = []
        method = "none"
        for item in items:
            level, method = without_season(item.y, m)
            # The noise is measured one season apart on the series itself: taking the season
            # out smooths the series, and first differences then read the noise as too small.
            # The average slope goes out too. Without that a steady rise reads as a row of
            # changes of level, and the last of them always looks recent.
            slope = steady_slope(level, len(level) // 2)
            level = level - slope * np.arange(len(level))
            cuts = mean_breaks(level, shortest, noise_variance(item.y, m))
            last = len(level) - cuts[-1] if cuts else len(level)
            found.append(
                {
                    "n_breaks": len(cuts),
                    "last_regime_share": last / len(level),
                    "last_regime_seasons": last / m,
                    "slope": slope,
                    "breaks": [panel.when(item.series, item.stretch.start + c) for c in cuts],
                }
            )
        scores = [
            ramp(f["last_regime_seasons"], good=3, bad=1) if f["n_breaks"] else 1.0 for f in found
        ]
        brief = [{k: f[k] for k in ("n_breaks", "last_regime_seasons")} for f in found]
        score, spread = score_series(ctx, panel, scores, brief)
        at = int(np.argmin(scores))
        shown = found[at]
        evidence: dict[str, Any] = {
            "n_breaks": shown["n_breaks"],
            "break_dates": shown["breaks"],
            "last_regime_share": shown["last_regime_share"],
            "last_regime_seasons": shown["last_regime_seasons"],
            "season_removed_by": method,
            "trend_removed_per_period": shown["slope"],
            "noise_from": "differences one season apart" if m > 1 else "first differences",
            "min_segment": shortest,
            **spread,
            **preparation_note(panel, items),
            **panel.evidence(),
        }
        if panel.is_panel:
            with_breaks = sum(f["n_breaks"] > 0 for f in found)
            evidence["series_with_breaks"] = with_breaks
            evidence["break_dates_of"] = panel.name(
                items[at].series, ctx.config.privacy.show_series_ids
            )
            summary = f"{with_breaks:,} of {len(found):,} series changed their level."
        elif not shown["n_breaks"]:
            summary = "No change of level found."
        else:
            unit = "observations" if m == 1 else f"seasons of {m}"
            summary = (
                f"{count(shown['n_breaks'], 'change')} of level, at "
                f"{', '.join(shown['breaks'])}. The series has been at its present level for "
                f"{shown['last_regime_seasons']:.1f} {unit}."
            )
        advice = []
        if any(f["n_breaks"] for f in found):
            advice.append(
                "Find out what happened at each change: a new price, a new way of measuring, "
                "a new market. The average slope of the series was taken out first, so a "
                "steady trend is not counted. A trend that speeds up or slows down is."
            )
        if score < self._pass_at:
            advice.append(
                "Train on the history since the last change only, or tell the model about "
                "the change with a feature that is 0 before it and 1 after."
            )
        return self.result(score=score, summary=summary, evidence=evidence, recommendations=advice)
