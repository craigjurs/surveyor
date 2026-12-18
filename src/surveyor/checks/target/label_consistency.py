"""target.label_consistency: do rows with the same features have the same target?"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from surveyor.checks._common import count, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.models.prep import target_values
from surveyor.profile import hashable

MAX_SPREAD = 0.1


@register_check
class LabelConsistency(Check):
    id = "target.label_consistency"
    version = "1.0.1"
    investigate = ("label-noise-review",)
    category = "target"
    title = "Consistent answers"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Finds rows whose features are exactly the same and checks whether their targets "
        "agree.",
        why="If two identical rows have different answers, no model can get both right. That sets "
        "a limit on how good any model can be.",
        bad_means="Some labels are wrong, or a feature that explains the difference is missing "
        "from the data.",
        analogy="It's like two copies of the same exam question with different answers in the key.",
        learn_more=["duplicates"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        features = ctx.feature_columns()
        if not features:
            return self.skip("needs a feature")
        y, labels = target_values(ctx, ctx.data)
        known = ~np.isnan(y)
        if not known.any():
            return self.skip("needs a row with a target")
        # A missing value gets the code -1, so two gaps count as equal.
        codes = pd.DataFrame(
            {i: pd.factorize(hashable(ctx.data[n]))[0] for i, n in enumerate(features)}
        )
        same = pd.util.hash_pandas_object(codes, index=False).to_numpy()[known]
        groups = pd.Series(y[known]).groupby(same)
        size = groups.size()
        repeated = size >= 2
        n_repeated = int(size[repeated].sum())
        n_rows = int(known.sum())
        evidence: dict[str, Any] = {
            "n_groups": int(repeated.sum()),
            "rows_in_groups": n_repeated,
        }
        if not n_repeated:
            return self.result(
                score=1.0,
                confidence=0.5,
                summary="No repeated feature rows; consistency not testable.",
                evidence=evidence,
            )
        if labels is not None:
            conflict = repeated & (groups.max() > groups.min())
        else:
            spread = groups.std(ddof=0) / (groups.mean().abs() + 1e-12)
            evidence["cv_within"] = float(spread[repeated].mean())
            conflict = repeated & (spread > MAX_SPREAD)
        affected = int(size[conflict].sum())
        evidence |= {
            "conflict_rate": affected / n_repeated,
            "affected_share": affected / n_rows,
        }
        advice = (
            [
                "Look at some of the rows that disagree. Either a label is wrong, or a feature "
                "that tells them apart is missing."
            ]
            if affected
            else []
        )
        return self.result(
            score=ramp(affected / n_rows, 0.005, 0.05),
            summary=f"{count(affected, 'row')} ({percent(affected / n_rows)}) share all features "
            "with a row that has a different target.",
            evidence=evidence,
            recommendations=advice,
        )
