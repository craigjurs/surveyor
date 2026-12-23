"""target.balance: do all classes have enough rows?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import mask_rare_labels
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.models.prep import target_values

SHOW_ALL_CLASSES = 20


@register_check
class Balance(Check):
    id = "target.balance"
    version = "1.1.0"
    investigate = ("imbalance-options",)
    category = "target"
    title = "Class balance"
    applies_to = frozenset({TaskType.CLASSIFICATION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Counts the rows of each class and measures how evenly they are spread.",
        why="A model learns little about a class it has seen a few times. With one very common "
        "class, it can look accurate by always guessing that one.",
        bad_means="At least one class is rare, so the model will probably miss it, and plain "
        "accuracy will hide that.",
        analogy="If you only ever practise with easy questions, one hard question in the exam "
        "will catch you out.",
        learn_more=["class-imbalance"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        y, labels = target_values(ctx, ctx.data)
        assert labels is not None
        counts = np.bincount(y[~np.isnan(y)].astype(np.int64), minlength=len(labels))
        if len(counts) < 2:
            return self.skip("needs at least 2 classes")
        shares = counts / counts.sum()
        entropy = float(-(shares * np.log(shares)).sum() / np.log(len(counts)))
        seen_smallest, seen_largest, seen = int(counts.min()), int(counts.max()), int(counts.sum())
        # With a sample of a large table, the counts are estimates for the table (SPEC-09 4.6.4).
        # Shares and ratios need no scaling, and rare labels are hidden by the rows that were seen.
        about = "about " if ctx.source_sampled else ""
        smallest = ctx.population(seen_smallest)
        by_label = dict(zip(labels, counts.tolist(), strict=True))
        if len(labels) > SHOW_ALL_CLASSES:
            by_label = mask_rare_labels(by_label, ctx.config.privacy.min_label_count)
        table = sorted(by_label.items(), key=lambda item: -item[1])[:SHOW_ALL_CLASSES]
        evidence: dict[str, Any] = {
            "n_classes": len(labels),
            "min_class_count": smallest,
            "imbalance_ratio": seen_largest / seen_smallest,
            "norm_entropy": entropy,
            "classes": [
                {"label": label, "count": ctx.population(n), "share": n / seen}
                for label, n in table
            ],
        }
        if ctx.source_sampled:
            evidence["estimated"] = True
        advice = []
        if entropy < 0.7:
            advice.append(
                "Keep the class shares equal when you split the data, give rare classes more "
                "weight, and report results for each class."
            )
        if smallest < 50:
            advice.append(
                f"Collect more rows of the smallest class. It has {about}{count(smallest, 'row')}."
            )
        return self.result(
            score=blend([(ramp(smallest, 200, 20), 0.5), (ramp(entropy, 0.90, 0.40), 0.5)]),
            severity=Severity.FAIL if smallest < 10 else None,
            summary=f"{len(labels)} classes; the smallest has {about}{count(smallest, 'row')} "
            f"({percent(seen_smallest / seen)}).",
            evidence=evidence,
            recommendations=advice,
        )
