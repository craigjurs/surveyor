"""quality.size: enough rows, overall and for each feature."""

from __future__ import annotations

from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, log_ramp, ramp, severity_from_score
from surveyor.core.severity import Severity
from surveyor.core.task import TaskType

MIN_ROWS = 30


@register_check
class Size(Check):
    id = "quality.size"
    version = "1.0.1"
    investigate = ("size-options",)
    category = "quality"
    title = "Number of rows"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset()
    blocking = True
    explanation = Explanation(
        what="Counts the rows, and the rows available for each feature.",
        why="A model learns patterns from examples. With few examples it learns accidents instead, "
        "and every extra feature is another place to find one.",
        bad_means="There are too few rows to tell a real pattern from chance.",
        analogy="Judging a restaurant from one meal tells you about that meal. Judging it from "
        "fifty tells you about the restaurant.",
        learn_more=["scoring"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        n_rows = len(ctx.data)
        n_features = len(ctx.feature_columns())
        rows_per_feature = n_rows / max(n_features, 1)
        score = blend(
            [
                (ramp(n_rows, good=1000, bad=50), 0.5),
                (log_ramp(rows_per_feature, good=50, bad=5), 0.5),
            ]
        )
        severity = severity_from_score(score, self._pass_at, self._warn_at)
        advice = []
        if n_rows < MIN_ROWS:
            severity = Severity.FAIL
            advice.append(f"Collect more rows. Surveyor stops at fewer than {MIN_ROWS}.")
        elif severity is not Severity.PASS:
            severity = Severity.WARN
            advice.append("Collect more rows, or use fewer features and a simple model.")
        return self.result(
            score=score,
            severity=severity,
            summary=f"The dataset has {n_rows:,} rows and {n_features:,} usable features, or "
            f"{rows_per_feature:,.0f} rows for each feature.",
            evidence={
                "n_rows": n_rows,
                "n_features": n_features,
                "rows_per_feature": rows_per_feature,
            },
            recommendations=advice,
        )
