"""Phase 0 only. SPEC-01 replaces this with ``quality.size``."""

from __future__ import annotations

from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType


@register_check
class RowCount(Check):
    id = "meta.row_count"
    version = "1.0.0"
    category = "quality"
    title = "Number of rows"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset()
    explanation = Explanation(
        what="Counts the rows in the dataset.",
        why="A model learns patterns from examples. With few examples it learns accidents instead.",
        bad_means="There are too few rows to tell a real pattern from chance.",
        analogy="Judging a restaurant from one meal tells you about that meal. Judging it from "
        "fifty tells you about the restaurant.",
        learn_more=["scoring"],
    )
    config_defaults = {"good_rows": 1000, "bad_rows": 30}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        params = self.params(ctx)
        n_rows, n_columns = ctx.data.shape
        score = ramp(n_rows, good=params["good_rows"], bad=params["bad_rows"])
        advice = [] if score >= 0.8 else ["Collect more rows before you rely on a model."]
        return self.result(
            score=score,
            summary=f"The dataset has {n_rows:,} rows and {n_columns:,} columns.",
            evidence={"n_rows": n_rows, "n_columns": n_columns},
            recommendations=advice,
        )
