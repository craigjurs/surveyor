"""target.validity: is the target there, and does it vary?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.models.prep import target_values

MAX_MISSING = 0.50
MIN_ROWS = 30
FEW_VALUES = 10


@register_check
class Validity(Check):
    id = "target.validity"
    version = "1.0.1"
    investigate = ("signal-diagnosis",)
    category = "target"
    title = "Usable target"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    blocking = True
    explanation = Explanation(
        what="Checks that the column you want to predict is filled in, has more than one value and "
        "has enough rows.",
        why="A model learns from rows where the answer is known. Without those there is nothing "
        "to learn.",
        bad_means="Many rows have no target, so they can't be used for training. The rows that "
        "are left may also not be typical.",
        analogy="It's like studying from a book of practice questions and finding that half the "
        "answer key is torn out.",
        learn_more=["missing-data"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        y, labels = target_values(ctx, ctx.data)
        known = y[~np.isnan(y)]
        rate = 1.0 - len(known) / len(y) if len(y) else 1.0
        evidence: dict[str, Any] = {"target_missing_rate": rate, "rows_with_target": len(known)}
        problems, advice = [], []
        if rate > MAX_MISSING:
            problems.append(f"{percent(rate)} of the rows have no target")
        if len(known) < MIN_ROWS:
            problems.append(f"only {count(len(known), 'row')} with a target")
        n_values = len(np.unique(known))
        if labels is not None:
            smallest = int(np.bincount(known.astype(np.int64)).min()) if len(known) else 0
            evidence |= {"n_classes": n_values, "min_class_count": smallest}
            if n_values < 2:
                problems.append("there are fewer than 2 classes")
        else:
            spread = float(np.std(known)) if len(known) else 0.0
            evidence |= {"n_unique": n_values, "std": spread}
            if n_values < 2:
                problems.append("every target value is the same")
            elif n_values <= FEW_VALUES:
                advice.append(
                    f"The target has only {n_values} distinct values. It may work better as "
                    "classes, or as an ordered scale."
                )
        if problems:
            return self.result(
                score=0.0,
                severity=Severity.FAIL,
                summary=f"The target can't be used: {' and '.join(problems)}.",
                evidence=evidence,
                recommendations=["Fix or replace the target before you go on.", *advice],
            )
        if rate > 0:
            advice.insert(0, "Find out why some rows have no target, and leave them out.")
        return self.result(
            score=ramp(rate, 0.0, 0.30),
            summary=f"{count(len(known), 'row')} with a target; {percent(rate)} have none.",
            evidence=evidence,
            recommendations=advice,
            blocking=False,
        )
