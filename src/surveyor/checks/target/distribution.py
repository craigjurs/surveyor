"""target.distribution: does the number to predict have extreme values or one very common value?"""

from __future__ import annotations

import numpy as np
from scipy import stats

from surveyor.checks._common import percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.models.prep import target_values

QUANTILES = (0.01, 0.05, 0.25, 0.50, 0.75, 0.95, 0.99)


@register_check
class Distribution(Check):
    id = "target.distribution"
    version = "1.0.1"
    investigate = ("signal-diagnosis",)
    category = "target"
    title = "Target distribution"
    applies_to = frozenset({TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Looks at the shape of the target: how lopsided it is, how extreme its largest values "
        "are, and whether one value is very common.",
        why="A few huge values can dominate the training, and a pile of equal values, often "
        "zeros, follows different rules from the rest.",
        bad_means="A standard regression will chase the extreme values, or blur two situations "
        "that need separate treatment.",
        analogy="When one billionaire walks into a café, the average wealth there says nothing "
        "about the other guests.",
        learn_more=["robust-outliers"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        y, _ = target_values(ctx, ctx.data)
        y = y[~np.isnan(y)]
        values, counts = np.unique(y, return_counts=True)
        if len(values) < 2 or len(y) < 4:
            return self.skip("needs a target with at least 2 values in 4 rows")
        skew = float(stats.skew(y, bias=False))
        kurtosis = float(stats.kurtosis(y, bias=False))
        mode_share = float(counts.max() / len(y))
        advice = []
        if skew > 1 and y.min() > 0:
            advice.append("Predict the logarithm of the target, and convert the result back.")
        elif abs(skew) > 1:
            advice.append("Use an error measure that large values don't dominate, such as MAE.")
        if mode_share > 0.3:
            advice.append(
                "Use a model in two parts: first whether the common value applies, then the "
                "number. For many zeros, a zero-inflated model does this."
            )
        return self.result(
            score=blend(
                [
                    (ramp(abs(skew), 1.0, 5.0), 0.4),
                    (ramp(kurtosis, 3.0, 30.0), 0.3),
                    (ramp(mode_share, 0.10, 0.60), 0.3),
                ]
            ),
            summary=f"Skewness is {skew:.1f}, excess kurtosis is {kurtosis:.1f}, and the most "
            f"common value covers {percent(mode_share)} of the rows.",
            evidence={
                "skewness": skew,
                "excess_kurtosis": kurtosis,
                "mode_share": mode_share,
                "n_unique": len(values),
                "quantiles": {f"p{round(q * 100):02d}": np.quantile(y, q) for q in QUANTILES},
            },
            recommendations=advice,
        )
