"""quality.duplicates: rows that repeat an earlier row in every column."""

from __future__ import annotations

import pandas as pd

from surveyor.checks._common import count, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.profile import hashable


@register_check
class Duplicates(Check):
    id = "quality.duplicates"
    version = "2.0.0"
    investigate = ("duplicate-groups",)
    category = "quality"
    title = "Duplicate rows"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Counts rows that repeat an earlier row in every column.",
        why="A copied row counts twice in training. If one copy lands in the test set, the model "
        "is graded on a question it has already seen.",
        bad_means="Many rows are copies, so you have fewer real examples than the row count says.",
        analogy="Ten people telling you the same rumour isn't ten sources if they all heard it "
        "from one person.",
        learn_more=["duplicates"],
    )
    config_defaults = {"good_rate": 0.01, "bad_rate": 0.20}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        if ctx.data.shape[1] == 0:
            return self.skip("needs a column")
        # A duplicate is a row that equals an earlier row in every column, IDs and time
        # included. Two rows that differ anywhere are two rows (proposal 0055).
        rows = ctx.data.apply(hashable)
        exact = rows.duplicated(keep="first")
        n_exact = int(exact.sum())
        rate = n_exact / len(rows)
        sizes = _group_sizes(rows) if n_exact else None

        score = ramp(rate, good=p["good_rate"], bad=p["bad_rate"], higher_is_better=False)
        advice = []
        if n_exact:
            advice.append("Remove exact copies, unless each one is a separate real event.")
        if rate > p["good_rate"]:
            advice.append("Keep copies of a row on the same side of the train and test split.")
        return self.result(
            score=score,
            summary=f"{count(n_exact, 'exact duplicate')} of an earlier row ({percent(rate)})."
            if rate
            else "No row repeats an earlier one.",
            evidence={
                "exact_rate": rate,
                "n_exact": n_exact,
                "n_duplicate_groups": 0 if sizes is None else len(sizes),
                "largest_group": 0 if sizes is None else int(sizes.max()),
            },
            recommendations=advice,
        )


def _group_sizes(rows: pd.DataFrame) -> pd.Series[int]:
    """Rows per distinct record, for records that appear more than once."""
    repeated = rows[rows.duplicated(keep=False)]
    sizes = repeated.groupby(list(rows.columns), dropna=False, observed=True, sort=False).size()
    return sizes[sizes > 1]
