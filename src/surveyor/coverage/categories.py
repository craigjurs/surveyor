"""Category columns as codes, for the coverage checks that count cells and groups."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.core.context import SurveyContext
from surveyor.core.evidence import RARE_LABEL
from surveyor.core.task import TaskType
from surveyor.coverage.space import counted_columns
from surveyor.profile import hashable

if TYPE_CHECKING:
    Ints = npt.NDArray[np.intp]

MAX_LEVELS = 50


@dataclass(frozen=True)
class Coded:
    """One category column: a code for each row (-1 where the value is missing) and its levels."""

    name: str
    codes: Ints
    labels: list[str]
    counts: Ints

    @property
    def n_levels(self) -> int:
        return len(self.labels)

    def label(self, code: int, min_count: int) -> str:
        """The level's label, or ``<rare>`` when fewer than ``min_count`` rows have it."""
        return self.labels[code] if self.counts[code] >= min_count else RARE_LABEL


def encode(column: pd.Series[Any]) -> Coded:
    codes, levels = pd.factorize(hashable(column), sort=True)
    codes = codes.astype(np.intp)
    return Coded(
        name=str(column.name),
        codes=codes,
        labels=[str(level) for level in levels],
        counts=np.bincount(codes[codes >= 0], minlength=len(levels)).astype(np.intp),
    )


def category_features(ctx: SurveyContext) -> tuple[list[str], list[str]]:
    """Categorical and boolean feature columns with at most 50 levels, and those with more."""
    features = set(ctx.feature_columns())
    names = [name for name in ctx.categorical_columns() if name in features]
    names += counted_columns(ctx)
    kept = [name for name in names if ctx.schema[name].n_unique <= MAX_LEVELS]
    return kept, [name for name in names if name not in kept]


def class_column(ctx: SurveyContext) -> str | None:
    """The target, when its values are classes."""
    if ctx.task.type is TaskType.CLASSIFICATION and ctx.task.target in ctx.data.columns:
        return ctx.task.target
    return None
