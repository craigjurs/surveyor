"""ts.intermittency: is the series mostly zeros?"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from surveyor.checks._common import percent
from surveyor.checks.ts._shared import FORECASTING, REQUIRES, TOO_FEW_TIMES, score_series
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel
from surveyor.timeseries.stats import demand_class

SCORED_ABOVE = 0.3
ADVICE = (
    "Use a method made for demand that comes now and then: Croston, SBA or TSB, or a model "
    "with a Tweedie or Poisson loss. Totals over a coarser frequency, such as weeks, have fewer "
    "zeros. Don't judge such forecasts with percentage errors: they break on zeros."
)


@register_check
class Intermittency(Check):
    id = "ts.intermittency"
    version = "1.0.0"
    investigate = ("intermittent-demand-options",)
    category = "temporal"
    title = "Zeros and sporadic demand"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Counts the periods where the target is zero, how long it takes on average from "
        "one period with demand to the next, and how much the size of the demand varies.",
        why="A series that is zero most of the time breaks the usual methods and the usual "
        "error measures. It needs its own.",
        bad_means="Most periods are zero. Standard forecasting models will do badly here.",
        analogy="Spare parts for a rare machine: nothing for months, then three at once. "
        "Averages tell you little about next month.",
        learn_more=["intermittent-demand"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        values = [s.y[np.isfinite(s.y)] for s in panel.picked()]
        values = [v for v in values if len(v)]
        if not values:
            return self.skip("the target has no value")
        if min(float(v.min()) for v in values) < 0:
            return self.skip("applies to a target that is never negative")
        found = [demand_class(v) for v in values]
        classes = Counter(f["class"] for f in found)
        typical = found[int(np.argsort([f["zero_share"] for f in found])[len(found) // 2])]
        evidence: dict[str, Any] = {**typical, **panel.evidence()}
        if panel.is_panel:
            evidence["class_shares"] = {k: v / len(found) for k, v in classes.items()}
            evidence["n_series_described"] = len(found)
        if max(f["zero_share"] for f in found) <= SCORED_ABOVE:
            name = classes.most_common(1)[0][0]
            return self.info(
                summary=f"{percent(typical['zero_share'])} of the periods are zero. Demand "
                f"class: {name}." + (" (typical series)" * panel.is_panel),
                evidence=evidence,
            )
        scores = [
            ramp(f["zero_share"], good=0.3, bad=0.9) if f["zero_share"] > SCORED_ABOVE else 1.0
            for f in found
        ]
        score, spread = score_series(ctx, panel, scores, found)
        evidence.update(spread)
        if panel.is_panel:
            many = sum(f["zero_share"] > SCORED_ABOVE for f in found)
            summary = (
                f"{many:,} of {len(found):,} series are zero in more than "
                f"{percent(SCORED_ABOVE)} of their periods. Most common class: "
                f"{classes.most_common(1)[0][0]}."
            )
        else:
            summary = (
                f"{percent(typical['zero_share'])} of the periods are zero, and demand comes "
                f"every {typical['adi']:.1f} periods on average. Demand class: "
                f"{typical['class']}."
            )
        return self.result(
            score=score, summary=summary, evidence=evidence, recommendations=[ADVICE]
        )
