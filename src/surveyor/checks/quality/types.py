"""quality.types: columns whose values are not stored as what they are."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pandas as pd

from surveyor.checks._common import name_list
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import mask_rare_labels
from surveyor.core.registry import register_check
from surveyor.core.rng import child_generator
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.profile import (
    LOW_CARDINALITY,
    NUMBERS_AS_TEXT,
    THOUSANDS,
    draw,
    is_text,
    numeric_values,
)

if TYPE_CHECKING:
    Column = pd.Series[Any]

NUMBERS_STORED_AS_TEXT = "numbers_stored_as_text"
MIXED_TYPES = "mixed_types"
INCONSISTENT_SPELLING = "inconsistent_spelling"
MAYBE_CATEGORICAL = "low_cardinality_integer"
MAX_GROUPS = 5

_ADVICE = {
    NUMBERS_STORED_AS_TEXT: "Convert {} to numbers. If they have thousands separators, set "
    "io.thousands.",
    MIXED_TYPES: "Find out what the words mean in {}, where numbers and other text are mixed. Then "
    "split or clean the values.",
    INCONSISTENT_SPELLING: "Make the spelling, case and spaces the same in {}. Today one category "
    "counts as several.",
    MAYBE_CATEGORICAL: "Check {}, where only a few whole numbers appear. If they are codes, not "
    "amounts, set the type to categorical.",
}


@register_check
class Types(Check):
    id = "quality.types"
    version = "1.0.1"
    investigate = ("type-cleanup",)
    category = "quality"
    title = "Type problems"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Looks for numbers stored as text, columns that mix numbers and words, and one "
        "category spelled in several ways.",
        why="Software trusts the stored type. Numbers kept as text can't be averaged, and 'Yes' "
        "and 'yes ' count as two answers.",
        bad_means="Many columns need cleaning before their values mean what they look like.",
        analogy="A spice rack where some jars say salt, some say SALT and one holds sugar. "
        "Everything is there, but you can't cook from the labels.",
        learn_more=["schema-inference"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        if ctx.data.shape[1] == 0:
            return self.skip("needs a column")
        columns: list[dict[str, Any]] = []
        for name, info in ctx.schema.items():
            values = ctx.data[name].dropna()
            flags = []
            groups: list[dict[str, int]] = []
            if NUMBERS_AS_TEXT in info.notes or THOUSANDS in info.notes:
                flags.append(NUMBERS_STORED_AS_TEXT)
            elif is_text(values) and 0.05 <= self._number_share(ctx, values) < 0.90:
                flags.append(MIXED_TYPES)
            if info.inferred is ColumnType.CATEGORICAL:
                groups = spelling_groups(values, ctx.config.privacy.min_label_count)
                if groups:
                    flags.append(INCONSISTENT_SPELLING)
            if LOW_CARDINALITY in info.notes:
                flags.append(MAYBE_CATEGORICAL)
            if flags:
                row: dict[str, Any] = {"name": name, "flags": flags}
                columns.append({**row, "spellings": groups[:MAX_GROUPS]} if groups else row)

        scored = [c for c in columns if set(c["flags"]) - {MAYBE_CATEGORICAL}]
        share = len(scored) / ctx.data.shape[1]
        advice = []
        for flag, text in _ADVICE.items():
            if names := [str(c["name"]) for c in columns if flag in c["flags"]]:
                advice.append(text.format(name_list(names)))
        return self.result(
            score=ramp(share, 0.0, 0.30),
            summary=f"{len(scored)} of {ctx.data.shape[1]} columns have a type problem."
            if scored
            else "No column has a type problem.",
            evidence={"frac_flagged": share, "columns": columns},
            recommendations=advice,
        )

    def _number_share(self, ctx: SurveyContext, values: Column) -> float:
        if not len(values):
            return 0.0
        rng = child_generator(ctx.config.seed, f"{self.id}:{values.name}")
        sample = draw(values, ctx.config.profile.max_rows, rng)
        return float(numeric_values(sample, ctx.config.io.thousands).notna().mean())


def spelling_groups(values: Column, min_count: int) -> list[dict[str, int]]:
    """Labels that match once case and spaces are ignored, biggest group first."""
    counts = values[values.map(lambda v: isinstance(v, str)).astype(bool)].value_counts()
    groups: dict[str, dict[str, int]] = {}
    for label, count in counts.items():
        if count:
            groups.setdefault(" ".join(str(label).split()).casefold(), {})[str(label)] = int(count)
    clashes = [g for g in groups.values() if len(g) > 1]
    clashes.sort(key=lambda g: -sum(g.values()))
    return [mask_rare_labels(g, min_count) for g in clashes]
