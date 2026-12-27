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
    version = "1.2.0"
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
        # A sample of a large table says nothing about how many rows there are (SPEC-09 4.6.4).
        sampled = ctx.source_sampled and ctx.total_rows is not None
        n_rows = ctx.total_rows if sampled and ctx.total_rows is not None else len(ctx.data)
        n_features = len(ctx.feature_columns())
        rows_per_feature = n_rows / max(n_features, 1)
        if ctx.task.type is TaskType.FORECASTING and n_rows >= MIN_ROWS:
            # Rows are moments here, not examples: 300 years of yearly values are a long
            # series. `ts.history` judges the length against the season and the horizon.
            return self.info(
                summary=f"The dataset has {n_rows:,} rows. `ts.history` says whether that is "
                "enough history for the horizon.",
                evidence={"n_rows": n_rows, "n_features": n_features},
            )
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
            f"{rows_per_feature:,.0f} rows for each feature."
            + (f" Surveyor loaded a sample of {len(ctx.data):,} rows." if sampled else ""),
            evidence={
                "n_rows": n_rows,
                "n_features": n_features,
                "rows_per_feature": rows_per_feature,
            }
            | ({"loaded_rows": len(ctx.data)} if sampled else {}),
            recommendations=advice,
        )
