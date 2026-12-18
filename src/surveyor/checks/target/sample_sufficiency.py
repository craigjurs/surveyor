"""target.sample_sufficiency: are there enough rows for this many features?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import log_ramp
from surveyor.core.task import TaskType
from surveyor.models.prep import model_features, target_values

MAX_PER_COLUMN = 20


@register_check
class SampleSufficiency(Check):
    id = "target.sample_sufficiency"
    version = "1.1.0"
    investigate = ("more-data-estimate",)
    category = "target"
    title = "Rows for each feature"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Divides the rows by the number of features. For classes it uses the rows of the "
        "smallest class, which is known as events per variable (Peduzzi and others, 1996).",
        why="With few rows for each feature, a model finds patterns that are only chance.",
        bad_means="There are too many features for this many rows. This is a rule of thumb: "
        "tree models cope better than linear ones, and the number you really need depends on "
        "the problem (Riley and others, 2020).",
        analogy="With three dots you can draw any picture you like. With three hundred, the "
        "picture is in the dots.",
        learn_more=["events-per-variable"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        names = model_features(ctx)
        if not names:
            return self.skip("needs a numeric or categorical feature")
        n_encoded = sum(self._width(ctx, name) for name in names)
        y, labels = target_values(ctx, ctx.data)
        known = y[~np.isnan(y)]
        if not len(known):
            return self.skip("needs a row with a target")
        evidence: dict[str, Any] = {"n_encoded_features": n_encoded}
        # With a sample of a large table, the counts are estimates for the table (SPEC-09 4.6.4).
        about = "about " if ctx.source_sampled else ""
        if ctx.source_sampled:
            evidence["estimated"] = True
        if labels is not None:
            smallest = ctx.population(int(np.bincount(known.astype(np.int64)).min()))
            ratio = smallest / n_encoded
            evidence |= {"min_class_count": smallest, "epv": ratio}
            score, enough = log_ramp(ratio, 20, 2), 20
            what = f"The smallest class has {about}{count(smallest, 'row')}"
        else:
            n_known = ctx.population(len(known))
            ratio = n_known / n_encoded
            evidence |= {"n_rows_with_target": n_known, "rpv": ratio}
            score, enough = log_ramp(ratio, 50, 5), 50
            what = f"There are {about}{count(n_known, 'row')} with a target"
        return self.result(
            score=score,
            summary=f"{what} for {count(n_encoded, 'encoded feature')}: {ratio:.1f} for each. "
            f"{enough} or more is comfortable.",
            evidence=evidence,
            recommendations=["Use fewer features, or collect more rows."] if score < 0.8 else [],
        )

    @staticmethod
    def _width(ctx: SurveyContext, name: str) -> int:
        """How many 0/1 columns a category needs; 1 for a number."""
        info = ctx.schema[name]
        if info.inferred is not ColumnType.CATEGORICAL:
            return 1
        return min(max(info.n_unique - 1, 1), MAX_PER_COLUMN)
