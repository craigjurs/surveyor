"""quality.constant: columns where nearly every row has the same value."""

from __future__ import annotations

from surveyor.checks._common import name_list, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.profile import hashable


@register_check
class Constant(Check):
    id = "quality.constant"
    version = "1.0.1"
    investigate = ("type-cleanup",)
    category = "quality"
    title = "Constant columns"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Finds columns where one value, or a gap, fills almost every row.",
        why="A column that never changes can't help tell one row from another. It can also be a "
        "sign that an export or a join went wrong.",
        bad_means="A large share of the columns carry almost no information.",
        analogy="A witness who answers yes to every question can't help you find out what "
        "happened.",
        learn_more=["cardinality"],
    )
    config_defaults = {"quasi_threshold": 0.99}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        threshold = self.params(ctx)["quasi_threshold"]
        n_rows, n_columns = ctx.data.shape
        if n_columns == 0:
            return self.skip("needs a column")
        flagged = []
        for name, info in ctx.schema.items():
            top = info.n_missing / n_rows
            # Every other distinct value takes at least one row, which caps the commonest one.
            if info.n_unique and (n_rows - info.n_unique + 1) / n_rows >= threshold:
                counts = hashable(ctx.data[name]).value_counts()
                top = max(top, int(counts.iloc[0]) / n_rows)
            if top >= threshold or info.inferred in (ColumnType.CONSTANT, ColumnType.EMPTY):
                flagged.append({"name": name, "top_share": top})
        names = [str(f["name"]) for f in flagged]
        return self.result(
            score=ramp(len(flagged) / n_columns, good=0.0, bad=0.30),
            summary=f"{len(flagged)} of {n_columns} columns hold one value in at least "
            f"{percent(threshold)} of the rows, or only one value at all."
            if flagged
            else "Every column varies.",
            evidence={"frac_flagged": len(flagged) / n_columns, "columns": flagged},
            recommendations=[
                f"Drop {name_list(names)}, or check why the values never change. Keep a rare flag "
                "if the rare case is what you want to find."
            ]
            if flagged
            else [],
        )
