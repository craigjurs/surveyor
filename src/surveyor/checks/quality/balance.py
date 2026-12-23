"""quality.balance: how the rows are spread over the values of each column with few values."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pandas as pd

from surveyor.checks._common import count, numeric_column, percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import RARE_LABEL
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.severity import Severity
from surveyor.core.task import TaskType
from surveyor.profile import hashable

if TYPE_CHECKING:
    Column = pd.Series[Any]

OTHER_LABEL = "<other>"
LOPSIDED = 0.5
"""A column is named in the summary when its commonest value fills this share of the rows."""
NAMED_IN_SUMMARY = 3
_LEVELLED = (ColumnType.CATEGORICAL, ColumnType.BOOLEAN)
_NUMERIC = (ColumnType.NUMERIC_CONTINUOUS, ColumnType.NUMERIC_DISCRETE)


def _label(value: Any) -> str:
    """A value as text: whole numbers without a decimal point."""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return f"{value:g}" if isinstance(value, float) else str(value)


def _phrase(level: dict[str, Any]) -> str:
    """One level as text: ``basic 41.0%``, ``39 other values 5.2%``."""
    kind = {OTHER_LABEL: "other", RARE_LABEL: "rare"}.get(level["value"])
    name = count(level["n_values"], f"{kind} value") if kind else level["value"]
    return f"{name} {percent(level['share'])}"


@register_check
class Balance(Check):
    id = "quality.balance"
    version = "1.0.0"
    investigate = ("type-cleanup",)
    category = "quality"
    title = "Balance of each column"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Lists what share of the rows holds each value, for every column with few values.",
        why="A model learns little about a group it has seen rarely, and a number such as "
        "accuracy says little when nearly all rows are alike. Whether 80 to 20 is a problem "
        "depends on what you want to do, so this check shows the shares and doesn't judge them.",
        bad_means="This check never fails. A lopsided column is something to know, not an error.",
        analogy="Before you read a survey you ask who answered it. If 85 of 100 answers came "
        "from one town, the survey mostly tells you about that town.",
        learn_more=["class-imbalance", "cardinality"],
    )
    config_defaults = {  # noqa: RUF012
        "counted_levels": 20,
        "listed_levels": 10,
        "many_levels": 50,
        "dominant_share": 0.5,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        params = self.params(ctx)
        columns: list[dict[str, Any]] = []
        many: list[dict[str, Any]] = []
        dominant: list[dict[str, Any]] = []
        lopsided: list[tuple[float, str]] = []
        names = [*ctx.feature_columns()]
        if ctx.task.target in ctx.data.columns and ctx.task.target not in names:
            names.append(str(ctx.task.target))
        for name in names:
            info = ctx.schema[name]
            numeric = info.inferred in _NUMERIC
            if not numeric and info.inferred not in _LEVELLED:
                continue
            values = numeric_column(ctx, name) if numeric else hashable(ctx.data[name])
            counts = values.value_counts()
            counts = counts[counts > 0]
            present = int(counts.sum())
            if present == 0:
                continue
            top_rows = int(counts.iloc[0])
            top_share = top_rows / present
            shown = top_rows >= ctx.config.privacy.min_label_count
            top = _label(counts.index[0]) if shown else RARE_LABEL
            if numeric and len(counts) > params["counted_levels"]:
                if top_share >= params["dominant_share"]:
                    dominant.append({"name": name, "value": top, "share": top_share})
                    lopsided.append((top_share, f"{name} ({percent(top_share)} are {top})"))
                continue
            if len(counts) > params["many_levels"]:
                many.append({"name": name, "n_unique": len(counts), "top_share": top_share})
                continue
            levels = self._levels(counts, present, ctx.config.privacy.min_label_count, params)
            columns.append(
                {
                    "name": name,
                    "n_unique": len(counts),
                    "top_share": top_share,
                    "missing_rate": info.missing_rate,
                    "balance": ", ".join(_phrase(x) for x in levels),
                    "levels": levels,
                }
            )
            if top_share >= LOPSIDED:
                what = f"are {top}" if numeric else top
                lopsided.append((top_share, f"{name} ({percent(top_share)} {what})"))
        listed = len(columns) + len(many) + len(dominant)
        if listed == 0:
            return self.skip("needs a category column or a number column with few values")
        named = [text for _, text in sorted(lopsided, key=lambda x: -x[0])[:NAMED_IN_SUMMARY]]
        lead = (
            f"The most lopsided column{'s' if len(named) > 1 else ''}: {', '.join(named)}."
            if named
            else "No column has a value that fills half the rows."
        )
        return self.result(
            score=1.0,
            severity=Severity.PASS,
            summary=f"{lead} Balance is listed for {count(listed, 'column')}.",
            evidence={
                "columns": columns,
                "dominant_values": dominant,
                "many_levels": many,
                "n_listed": listed,
            },
        )

    @staticmethod
    def _levels(
        counts: Column, present: int, min_count: int, params: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """The commonest values with their rows and shares, then the rest as one line, then the
        values too rare to show (R-00.23)."""
        frequent = counts[counts >= min_count]
        rare = counts[counts < min_count]
        head = frequent.iloc[: params["listed_levels"]]
        rest = frequent.iloc[params["listed_levels"] :]
        levels = [
            {"value": _label(value), "rows": int(rows), "share": int(rows) / present}
            for value, rows in head.items()
        ]
        if len(rest):
            rows = int(rest.sum())
            levels.append(
                {
                    "value": OTHER_LABEL,
                    "rows": rows,
                    "share": rows / present,
                    "n_values": len(rest),
                }
            )
        if len(rare):
            rows = int(rare.sum())
            levels.append(
                {"value": RARE_LABEL, "rows": rows, "share": rows / present, "n_values": len(rare)}
            )
        return levels
