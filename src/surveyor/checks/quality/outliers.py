"""quality.outliers: values far from the middle of their column."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from surveyor.checks._common import name_list, numeric_column, percent, sample_note
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.profile import as_float_matrix

Floats = npt.NDArray[np.float64]

GOOD_RATE, BAD_RATE = 0.01, 0.10
Z_LIMIT = 3.5
Z_FACTOR = 0.6745
"""Makes the MAD comparable to a standard deviation for normal data."""
IQR_FACTOR = 3.0
SAMPLE_ROWS = 50_000


@dataclass(frozen=True)
class Fences:
    rate: float
    method: str
    lower: float | None
    upper: float | None


@register_check
class Outliers(Check):
    id = "quality.outliers"
    version = "3.0.1"
    investigate = ("outlier-review",)
    category = "quality"
    title = "Outliers"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"numeric>=1"})
    explanation = Explanation(
        what="Finds values far from the middle of their column, using the median and the typical "
        "distance from it, so the extremes can't hide themselves.",
        why="One wild value can drag an average or a fitted line a long way. It may be a typing "
        "error or the most interesting row you have.",
        bad_means="Many values sit far outside their column's usual range.",
        analogy="If a billionaire walks into a cafe, the average customer becomes a millionaire. "
        "The median customer doesn't change.",
        learn_more=["robust-outliers"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        names = ctx.columns_of(ColumnType.NUMERIC_CONTINUOUS)
        found = {}
        for name in names:
            values = numeric_column(ctx, name).to_numpy()
            values = values[~np.isnan(values)]
            if len(values):
                found[name] = find_fences(values)
        if not found:
            return self.skip("needs a continuous numeric column")

        rate = float(np.mean([f.rate for f in found.values()]))
        worst = sorted(
            (n for n in found if found[n].rate > GOOD_RATE), key=lambda n: -found[n].rate
        )
        sample = ctx.sample(SAMPLE_ROWS, "outliers")
        numeric = [numeric_column(ctx, n).loc[sample.index] for n in ctx.numeric_columns()]
        seed = int(ctx.rng_for(self.id).integers(2**31 - 1))
        advice = (
            [
                f"Look at the extreme values in {name_list(worst)}. Fix errors, keep real "
                "extremes, and consider a log scale or a model that tolerates them."
            ]
            if worst
            else []
        )
        return self.result(
            score=ramp(rate, good=GOOD_RATE, bad=BAD_RATE),
            summary=f"{percent(rate)} of the values in {len(found)} continuous "
            f"{'column' if len(found) == 1 else 'columns'} are outliers, on average.",
            evidence={
                "mean_rate": rate,
                "columns": [
                    {
                        "name": n,
                        "rate": f.rate,
                        "method": f.method,
                        "lower_fence": f.lower,
                        "upper_fence": f.upper,
                    }
                    for n, f in found.items()
                ],
                "iforest_flag_rate": isolation_rate(as_float_matrix(numeric), seed),
                **sample_note(ctx, sample),
            },
            recommendations=advice,
        )


LONG_TAIL = 0.2
"""Quartile skewness above this, in a column without negative values, is a long tail."""


def find_fences(values: Floats) -> Fences:
    """The share of outliers and the limits that define them. Infinity always counts as one.

    Prices, counts and incomes have a long tail: most values are small and a few are large. That
    is their shape, not an error. Such a column is judged on its logarithms.
    """
    finite = values[np.isfinite(values)]
    positive = values[values > 0]
    if len(finite) and finite.min() >= 0 and len(positive):
        logs = np.log(positive)
        more_even = tail_ratio(logs[np.isfinite(logs)]) < tail_ratio(finite)
        if quartile_skewness(finite) > LONG_TAIL and more_even:
            found = _fences(logs)
            return Fences(
                found.rate * len(positive) / len(values),  # zeros count as normal values
                f"{found.method}_log",
                None if found.lower is None else float(np.exp(found.lower)),
                None if found.upper is None else float(np.exp(found.upper)),
            )
    return _fences(values)


def quartile_skewness(values: Floats) -> float:
    """``(Q1 + Q3 - 2 * median) / (Q3 - Q1)``: -1 to 1, and 0 for an even spread. A few extreme
    values hardly move it. 0 when the middle half of the values is one value."""
    if not len(values):
        return 0.0
    q1, middle, q3 = (float(q) for q in np.quantile(values, [0.25, 0.5, 0.75]))
    return (q1 + q3 - 2 * middle) / (q3 - q1) if q3 > q1 else 0.0


def tail_ratio(values: Floats) -> float:
    """How much longer one tail is than the other: 1 for even tails. The tails run from the median
    to the 5th and the 95th percentile, so unlike the quartiles they see a tail of small values."""
    if not len(values):
        return float("inf")
    low, middle, high = (float(q) for q in np.quantile(values, [0.05, 0.5, 0.95]))
    up, down = high - middle, middle - low
    return float("inf") if min(up, down) <= 0 else max(up / down, down / up)


def _fences(values: Floats) -> Fences:
    finite = values[np.isfinite(values)]
    if not len(finite):
        return Fences(1.0, "infinite", None, None)
    middle = float(np.median(finite))
    mad = float(np.median(np.abs(finite - middle)))
    if mad > 0:
        method, reach = "modified_z", Z_LIMIT * mad / Z_FACTOR
        lower, upper = middle - reach, middle + reach
    else:
        q1, q3 = (float(q) for q in np.quantile(finite, [0.25, 0.75]))
        if q3 > q1:
            method, reach = "iqr", IQR_FACTOR * (q3 - q1)
            lower, upper = q1 - reach, q3 + reach
        else:
            # Half the values or more are identical. A rare departure is an outlier, a common
            # one is just the rest of the distribution.
            rate = float(np.mean(values != middle))
            if rate < 0.01:
                return Fences(rate, "not_median", middle, middle)
            return Fences(float(np.mean(~np.isfinite(values))), "none", None, None)
    return Fences(float(np.mean((values < lower) | (values > upper))), method, lower, upper)


def isolation_rate(matrix: Floats, seed: int) -> float:
    """Share of rows that an isolation forest finds unusual across all numeric columns."""
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import RobustScaler

    matrix = matrix[:, ~np.isnan(matrix).all(axis=0)]
    if not matrix.shape[1]:  # every column holds only infinity or gaps
        return 0.0
    middle = np.nanmedian(matrix, axis=0)
    filled = np.where(np.isnan(matrix), middle, matrix)
    # The forest works in float32, which can't hold the largest float64 values.
    scaled = np.clip(RobustScaler().fit_transform(filled), -1e30, 1e30)
    forest = IsolationForest(n_estimators=200, contamination="auto", random_state=seed)
    return float(np.mean(forest.fit_predict(scaled) == -1))
