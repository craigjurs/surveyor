"""quality.cardinality: categories with too many levels, or levels with too few rows."""

from __future__ import annotations

from typing import Any

from surveyor.checks._common import count, name_list, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import mask_rare_labels
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.profile import hashable

HIGH_LEVELS = 50
HIGH_RATIO = 0.05
TOP_LEVELS = 10


@register_check
class Cardinality(Check):
    id = "quality.cardinality"
    version = "1.0.1"
    investigate = ("type-cleanup",)
    category = "quality"
    title = "Category levels"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Counts the levels of each categorical column and the rows that sit in rare levels.",
        why="A model needs several examples of a level to learn what it means. Levels it has seen "
        "once or twice teach it noise.",
        bad_means="Some columns have so many levels, or so many rare ones, that a model can't "
        "learn from them as they are.",
        analogy="You can learn what regulars at a shop like. You can't learn much about a "
        "hundred people who each came in once.",
        learn_more=["cardinality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        names = ctx.columns_of(ColumnType.CATEGORICAL)
        if not names:
            return self.skip("needs a categorical column")
        rare_below = max(5.0, 0.01 * len(ctx.data))
        columns: list[dict[str, Any]] = []
        for name in names:
            info = ctx.schema[name]
            counts = hashable(ctx.data[name]).value_counts()
            counts = counts[counts > 0]
            rare = counts[counts < rare_below]
            columns.append(
                {
                    "name": name,
                    "n_unique": info.n_unique,
                    "high_cardinality": info.n_unique > HIGH_LEVELS
                    and info.unique_ratio > HIGH_RATIO,
                    "n_rare_levels": len(rare),
                    "rare_share": int(rare.sum()) / max(int(counts.sum()), 1),
                    "top_levels": mask_rare_labels(
                        counts.head(TOP_LEVELS).to_dict(), ctx.config.privacy.min_label_count
                    ),
                }
            )
        high = [str(c["name"]) for c in columns if c["high_cardinality"]]
        many_rare = [str(c["name"]) for c in columns if c["rare_share"] > 0.02]
        frac_high = len(high) / len(names)
        mean_rare = sum(c["rare_share"] for c in columns) / len(names)
        advice = []
        if high:
            advice.append(
                f"Group the levels of {name_list(high)}, or use an encoding made for many levels. "
                "One column per level would be too many."
            )
        if many_rare:
            advice.append(f"Merge rare levels into an 'other' level in {name_list(many_rare)}.")
        return self.result(
            score=blend([(ramp(frac_high, 0.0, 0.5), 0.5), (ramp(mean_rare, 0.02, 0.30), 0.5)]),
            summary=f"{len(high)} of {count(len(names), 'category column')} with too many levels; "
            f"on average {percent(mean_rare)} of the rows are in rare levels.",
            evidence={"frac_high": frac_high, "mean_rare": mean_rare, "columns": columns},
            recommendations=advice,
        )
