"""quality.duplicates: repeated rows, including copies that differ only by an ID."""

from __future__ import annotations

import pandas as pd

from surveyor.checks._common import count, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.profile import REPEATING_KEY, hashable, is_row_key_name


@register_check
class Duplicates(Check):
    id = "quality.duplicates"
    version = "1.2.0"
    investigate = ("duplicate-groups",)
    category = "quality"
    title = "Duplicate rows"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Counts rows that repeat an earlier row, with and without the ID and time columns.",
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
        rows = ctx.data.apply(hashable)
        ignored = {*row_keys(ctx), ctx.task.time}
        series = ctx.task.type is TaskType.FORECASTING
        if series:
            # A series takes the same value at many times, and two series can agree at one
            # time. Neither is a copy, so the time and the series stay in the comparison.
            ignored -= {ctx.task.time, *ctx.task.groups}
        besides = "IDs" if series else "IDs and time"
        kept = [c for c in rows.columns if c not in ignored]
        exact = rows.duplicated(keep="first")
        # Without any column left, there is nothing to compare but the IDs themselves.
        hidden = rows.duplicated(subset=kept, keep="first") if kept else exact
        n_exact, n_hidden = int(exact.sum()), int(hidden.sum())
        exact_rate, hidden_rate = n_exact / len(rows), n_hidden / len(rows)
        sizes = _group_sizes(rows[kept] if kept else rows) if max(n_exact, n_hidden) else None

        rate = max(exact_rate, hidden_rate)
        score = ramp(rate, good=p["good_rate"], bad=p["bad_rate"], higher_is_better=False)
        advice = []
        if n_exact:
            advice.append("Remove exact copies, unless each one is a separate real event.")
        if n_hidden > n_exact:
            advice.append(
                f"{n_hidden - n_exact:,} more rows match an earlier row in everything except "
                f"{'the ID columns' if series else 'the ID or time columns'}. Check whether the "
                "same record was loaded twice."
            )
        if rate > p["good_rate"]:
            advice.append("Keep copies of a row on the same side of the train and test split.")
        return self.result(
            score=score,
            summary=f"{count(n_exact, 'exact duplicate')} of an earlier row "
            f"({percent(exact_rate)}), and {n_hidden:,} ({percent(hidden_rate)}) if you ignore "
            f"{besides}."
            if rate
            else "No row repeats an earlier one.",
            evidence={
                "exact_rate": exact_rate,
                "hidden_rate": hidden_rate,
                "n_exact": n_exact,
                "n_hidden": n_hidden,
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


def row_keys(ctx: SurveyContext) -> list[str]:
    """The identifier columns that only number a row, so two copies of a record differ in them.

    A key that repeats says which user or order a row belongs to, and a unique name says what
    the row is. Both are content and stay in the comparison.
    """
    return [
        name
        for name in ctx.columns_of(ColumnType.IDENTIFIER)
        if REPEATING_KEY not in ctx.schema[name].notes
        and (ctx.schema[name].overridden or is_row_key_name(name))
    ]
