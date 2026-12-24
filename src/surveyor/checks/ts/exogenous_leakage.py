"""ts.exogenous_leakage: does another column know the target before it happens?"""

from __future__ import annotations

from functools import partial
from typing import Any

import numpy as np

from surveyor.checks._common import count, name_list
from surveyor.checks.target.leakage import rank_agreement, single_feature_score
from surveyor.checks.ts._shared import FORECASTING, REQUIRES, TOO_FEW_TIMES
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.models.cv import make_splits, run_together, why_not
from surveyor.models.prep import model_data
from surveyor.profile import NUMERIC, numeric_values
from surveyor.timeseries.panel import MIN_TIMES, Panel, build_panel
from surveyor.timeseries.stats import lag_profile, peak_lag
from surveyor.timeseries.timing import Floats

MAX_COLUMNS = 100
MAX_LAG = 100
MAX_SERIES = 20
FOLDS = 3
LEAK_R2 = 0.98
MOVES_WITH = 0.5
SHOWN = 10
FLAGGED = ("ahead_of_target", "tracks_level")


@register_check
class ExogenousLeakage(Check):
    id = "ts.exogenous_leakage"
    version = "1.0.0"
    investigate = ("time-leakage-forensics",)
    category = "temporal"
    title = "Leakage over time"
    applies_to = FORECASTING
    requires = REQUIRES
    blocking = True
    explanation = Explanation(
        what="Looks at every other numeric column in two ways. Can it tell the target of the "
        "same moment almost exactly? And when the column and the target change, which of the "
        "two changes first?",
        why="At the moment you make a forecast, you only have what is known by then. A column "
        "that is the target under another name, or that already holds what the target does "
        "next, makes a model look perfect in testing and useless in real use.",
        bad_means="A column gives the target away. Remove it, or find out when it is recorded, "
        "before you fit anything.",
        analogy="Forecasting tomorrow's rain with a column that says whether people carried "
        "umbrellas tomorrow.",
        learn_more=["time-leakage", "rolling-origin-backtest"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        if panel.n_times < MIN_TIMES:
            return self.skip(TOO_FEW_TIMES)
        names = [n for n in ctx.feature_columns() if ctx.schema[n].inferred in NUMERIC]
        if not names:
            return self.skip(
                "no numeric feature columns besides the time, the groups and the target"
            )
        names = names[:MAX_COLUMNS]
        known = [n for n in names if n in set(ctx.config.timeseries.known_future)]
        levels, gap = _same_time(ctx, names, int(ctx.rng_for(self.id).integers(2**31 - 1)))
        max_lag = min(max(panel.m, 1), MAX_LAG)
        found: list[dict[str, Any]] = []
        for name in names:
            lag, r = peak_lag(_profile(ctx, panel, name, max_lag))
            level = levels.get(name, 0.0)
            moves = abs(r) > MOVES_WITH
            if name in known:
                flag = "known_future"
            elif moves and lag == 0 and level >= LEAK_R2:
                flag = "leak"
            elif moves and lag > 0:
                flag = "ahead_of_target"
            elif moves and lag < 0:
                flag = "lag_of_target"
            elif level >= LEAK_R2:
                flag = "tracks_level"
            else:
                flag = None
            found.append(
                {
                    "feature": name,
                    "flag": flag,
                    "same_time_r2": level,
                    "peak_lag": lag,
                    "peak_correlation": r,
                }
            )
        order = {"leak": 0, "ahead_of_target": 1, "tracks_level": 2}
        found.sort(key=lambda f: (order.get(f["flag"], 3), -f["same_time_r2"]))
        by_flag = {
            flag: [f["feature"] for f in found if f["flag"] == flag]
            for flag in ("leak", *FLAGGED, "lag_of_target")
        }
        leaks = by_flag["leak"]
        n_flagged = sum(len(by_flag[flag]) for flag in FLAGGED)
        undeclared = [n for n in names if n not in known]
        evidence: dict[str, Any] = {
            "n_columns_tested": len(names),
            **{f"n_{flag}": len(columns) for flag, columns in by_flag.items()},
            "n_known_future": len(known),
            "n_not_declared_known": len(undeclared),
            "max_lag": max_lag,
            "columns": found[:SHOWN],
            **({} if gap is None else {"cv_scheme": "forward_chaining", "cv_gap": gap}),
            **panel.evidence(),
        }
        advice = [
            _ADVICE[flag].format(names=name_list(by_flag[flag]))
            for flag in _ADVICE
            if by_flag[flag]
        ]
        advice.append(
            f"When you build features from the target, such as lags and rolling averages, use "
            f"only values at least {panel.horizon} steps back, the horizon, and windows that "
            "end there. Calendar and holiday columns are known in advance and are safe."
        )
        if undeclared:
            advice.append(
                f"{name_list(undeclared)}: a model that uses "
                f"{'this column' if len(undeclared) == 1 else 'these columns'} needs "
                "the value at the time it forecasts for. If you know it in advance, as with "
                "holidays or planned prices, name the column in [timeseries] known_future. If "
                "not, use its past values only, or forecast it too."
            )
        if leaks:
            summary = (
                f"{name_list(leaks)} {'is' if len(leaks) == 1 else 'are'} the target of the "
                "same moment under another name."
            )
        elif n_flagged:
            parts = []
            if by_flag["ahead_of_target"]:
                parts.append(
                    f"{name_list(by_flag['ahead_of_target'])} "
                    f"change{'s' if len(by_flag['ahead_of_target']) == 1 else ''} "
                    "before the target does"
                )
            if by_flag["tracks_level"]:
                parts.append(
                    f"{name_list(by_flag['tracks_level'])} "
                    f"follow{'s' if len(by_flag['tracks_level']) == 1 else ''} the "
                    "level of the target closely"
                )
            summary = f"{count(n_flagged, 'column')} to check: {'; '.join(parts)}."
        else:
            summary = (
                f"None of the {count(len(names), 'numeric column')} gives the target away."
                if len(names) > 1
                else f"{names[0]} does not give the target away."
            )
        return self.result(
            score=0.0 if leaks else ramp(n_flagged, good=0, bad=3),
            severity=Severity.FAIL if leaks else None,
            blocking=bool(leaks),
            summary=summary,
            evidence=evidence,
            recommendations=advice,
        )


_ADVICE = {
    "leak": "Remove {names}, or find out how it is made: it holds the target of the same moment.",
    "ahead_of_target": "Check when {names} is recorded. It changes before the target does. "
    "That is either a true early signal, which is valuable, or a column that was filled in "
    "afterwards with knowledge of the future.",
    "tracks_level": "Check {names}: it follows the level of the target almost exactly, though "
    "not its changes. A calendar column such as the year does this on a series with a trend. "
    "If so, name it in [timeseries] known_future.",
    "lag_of_target": "{names} follows the target with a delay, as a lag feature does. That is "
    "allowed, as long as the delay is at least as long as your horizon.",
}


def _same_time(
    ctx: SurveyContext, names: list[str], random_state: int
) -> tuple[dict[str, float], int | None]:
    """How well each column alone tells the target of the same row: the larger of the R² of a
    small model on later rows and the squared rank correlation. With it the gap between the
    rows a model learned from and the rows it was tested on, or None when no model was fitted."""
    data = model_data(ctx)
    index = {name: i for i, name in enumerate(data.names)}
    ranked = {
        n: rank_agreement(data.x[:, index[n]], data.y) if len(data.y) > 2 else 0.0
        for n in names
        if n in index
    }
    gap: int | None = None
    if why_not(data) is None:
        splits, gap = make_splits(data, FOLDS, random_state, ctx.task.horizon or 0)
        unsure = [n for n, value in ranked.items() if value < LEAK_R2]
        scores = run_together(
            [
                partial(single_feature_score, data.columns([index[n]]), splits, random_state)
                for n in unsure
            ]
        )
        for name, value in zip(unsure, scores, strict=True):
            if np.isfinite(value):
                ranked[name] = max(ranked[name], float(value))
    return {name: max(0.0, float(value)) for name, value in ranked.items()}, gap


def _profile(ctx: SurveyContext, panel: Panel, name: str, max_lag: int) -> Floats:
    """The lag profile of a column against the target, averaged over the longest series."""
    values = numeric_values(ctx.data[name], ctx.config.io.thousands)
    x = values.to_numpy(dtype=np.float64, na_value=np.nan)
    x = np.where(np.isfinite(x), x, np.nan)
    runs = panel.aggregate(x)
    series = sorted(panel.picked(), key=lambda s: -len(s.at))[:MAX_SERIES]
    profiles = [
        lag_profile(s.regular(runs[s.runs]), s.regular(), max_lag) for s in series if len(s.at) > 2
    ]
    if not profiles:
        return np.full(2 * max_lag + 1, np.nan)
    stacked = np.vstack(profiles)
    seen = np.isfinite(stacked).sum(axis=0)
    total = np.where(np.isfinite(stacked), stacked, 0.0).sum(axis=0)
    out: Floats = np.where(seen > 0, total / np.maximum(seen, 1), np.nan)
    return out
