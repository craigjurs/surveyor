"""ts.gaps: which periods have no observation?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.ts._shared import FORECASTING, REQUIRES, TOO_FEW_TIMES, score_series
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp, worst
from surveyor.timeseries.panel import MIN_TIMES, Panel, Series, build_panel

SHOWN = 10


@register_check
class Gaps(Check):
    id = "ts.gaps"
    version = "1.0.0"
    investigate = ("time-index-repair",)
    category = "temporal"
    title = "Missing periods"
    applies_to = FORECASTING
    requires = REQUIRES
    explanation = Explanation(
        what="Lists every period between the first and the last observation at the frequency "
        "of the series, and counts those without a target value.",
        why="Most forecasting methods need a value for every period. A long gap also hides "
        "what the series did there, and no method can give that back.",
        bad_means="Many periods are missing, or one gap is longer than a quarter of a season.",
        analogy="A film with frames cut out. A few missing frames you don't notice. A missing "
        "scene and you lose the plot.",
        learn_more=["frequency-and-seasonality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        found = [_gaps(s) for s in panel.picked()]
        scores = [
            worst(
                ramp(g["missing_period_share"], 0.01, 0.20),
                ramp(g["longest_gap_periods"] / panel.m, 0.25, 2.0),
            )
            for g in found
        ]
        score, spread = score_series(ctx, panel, scores, [_brief(g) for g in found])
        at = int(np.argmin(scores))
        series, shown = panel.picked()[at], found[at]
        table = [
            {
                "start": panel.when(series, a),
                "end": panel.when(series, b),
                "periods": int(b - a + 1),
            }
            for a, b in shown["gaps"][:SHOWN]
        ]
        expected = sum(g["n_expected"] for g in found)
        missing = sum(g["n_missing"] for g in found)
        longest = max(g["longest_gap_periods"] for g in found)
        evidence: dict[str, Any] = {
            "missing_period_share": missing / expected if expected else 0.0,
            "n_missing_periods": missing,
            "n_expected_periods": expected,
            "longest_gap_periods": longest,
            "n_gaps": sum(g["n_gaps"] for g in found),
            "gap_table": table,
            **spread,
            **panel.evidence(),
        }
        if panel.is_panel:
            evidence["gap_table_of"] = panel.name(series, ctx.config.privacy.show_series_ids)
        if not missing:
            return self.result(score=score, summary="No period is missing.", evidence=evidence)
        summary = (
            f"{count(missing, 'period')} of {expected:,} ({percent(missing / expected)}) "
            f"{'has' if missing == 1 else 'have'} no value. The longest gap is "
            f"{count(longest, 'period')}"
        )
        if table and not panel.is_panel:
            summary += f", from {table[0]['start']}"
        advice = [
            "Find out what a missing period means. If it means that nothing happened, such as "
            "no sales, fill it with 0. If the value exists and was not recorded, a short gap "
            "can be filled from its neighbours and a long one can't."
        ]
        if ctx.source_sampled:
            advice.insert(
                0,
                "Only a part of the table was loaded, so some of these gaps may be rows that "
                "were not loaded.",
            )
        return self.result(
            score=score,
            confidence=0.5 if ctx.source_sampled and not panel.is_panel else 1.0,
            summary=summary + ".",
            evidence=evidence,
            recommendations=advice,
        )


def _gaps(series: Series) -> dict[str, Any]:
    """The runs of grid positions without a target value, longest first."""
    grid = np.isfinite(series.observed())
    start = int(series.at[np.flatnonzero(np.isfinite(series.y))[0]]) if grid.any() else 0
    edges = np.diff(np.concatenate([[1], grid.astype(np.int8), [1]]))
    begins, ends = np.flatnonzero(edges == -1), np.flatnonzero(edges == 1) - 1
    order = np.argsort(-(ends - begins), kind="stable")
    gaps = [(int(begins[i]) + start, int(ends[i]) + start) for i in order]
    n_missing = int((~grid).sum())
    return {
        "n_expected": len(grid),
        "n_missing": n_missing,
        "missing_period_share": n_missing / len(grid) if len(grid) else 0.0,
        "longest_gap_periods": int(ends[order[0]] - begins[order[0]] + 1) if len(order) else 0,
        "n_gaps": len(gaps),
        "gaps": gaps,
    }


def _brief(found: dict[str, Any]) -> dict[str, Any]:
    keys = ("missing_period_share", "longest_gap_periods")
    return {key: found[key] for key in keys}


def has_usable_series(panel: Panel) -> bool:
    return panel.n_times >= MIN_TIMES
