"""What a check can see while it runs (SPEC-00 4.4)."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from typing import Any, TypeVar, cast

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.config import SurveyConfig
from surveyor.core import cache_keys
from surveyor.core.schema import ColumnSchema, ColumnType
from surveyor.core.task import TaskSpec

T = TypeVar("T")

_COLUMN_REQUIREMENTS = ("target", "time", "text")
_COUNT_REQUIREMENT = re.compile(r"^(numeric|categorical|rows)>=(\d+)$")


def is_valid_requirement(requirement: str) -> bool:
    return requirement in _COLUMN_REQUIREMENTS or bool(_COUNT_REQUIREMENT.match(requirement))


class SharedCache:
    """Values computed once and kept for the duration of one survey."""

    def __init__(self) -> None:
        self._values: dict[str, Any] = {}

    def get_or_compute(self, key: str, fn: Callable[[], T]) -> T:
        if key not in self._values:
            self._values[key] = fn()
        return cast(T, self._values[key])

    def __contains__(self, key: str) -> bool:
        return key in self._values


@dataclass
class SurveyContext:
    data: pd.DataFrame
    """Read-only by convention: copy before changing."""
    task: TaskSpec
    config: SurveyConfig
    schema: dict[str, ColumnSchema]
    """Column name -> what the profiler found, in column order."""
    rng_for: Callable[[str], np.random.Generator]
    """``rng_for(check_id)`` returns that check's generator, always from the start."""
    cache: SharedCache = field(default_factory=SharedCache)
    reference: pd.DataFrame | None = None
    sample_index: npt.NDArray[np.intp] | None = None
    total_rows: int | None = None
    sample_fraction: float = 1.0

    def sample(self, max_rows: int, key: str) -> pd.DataFrame:
        """All rows if there are at most ``max_rows``, else a simple random sample in row order.

        A check that samples must put ``sampled``, ``sample_rows`` and ``total_rows`` in evidence.
        """
        n = len(self.data)
        if n <= max_rows:
            return self.data

        def draw() -> npt.NDArray[np.intp]:
            picked = self.rng_for(f"sample:{key}").choice(n, size=max_rows, replace=False)
            return np.sort(picked).astype(np.intp)

        positions = self.cache.get_or_compute(f"{cache_keys.SAMPLE}:{max_rows}:{key}", draw)
        return self.data.iloc[positions]

    def meets(self, requirement: str) -> bool:
        """Whether the data and task satisfy one requirement string."""
        if requirement in _COLUMN_REQUIREMENTS:
            declared = getattr(self.task, requirement)
            if declared is None:
                return False
            names = [declared] if isinstance(declared, str) else list(declared)
            return bool(names) and all(name in self.data.columns for name in names)
        match = _COUNT_REQUIREMENT.match(requirement)
        if match is None:
            raise ValueError(f"unknown requirement {requirement!r}")
        return self._count(match.group(1)) >= int(match.group(2))

    def _count(self, kind: str) -> int:
        if kind == "rows":
            return len(self.data)
        return len(self.numeric_columns() if kind == "numeric" else self.categorical_columns())

    def columns_of(self, *types: ColumnType, exclude: Collection[str] = ()) -> list[str]:
        """Names of the columns with one of these types, in column order."""
        return [n for n, c in self.schema.items() if c.inferred in types and n not in exclude]

    def numeric_columns(self) -> list[str]:
        return self.columns_of(ColumnType.NUMERIC_CONTINUOUS, ColumnType.NUMERIC_DISCRETE)

    def categorical_columns(self, max_levels: int | None = None) -> list[str]:
        """Categorical and boolean columns, with at most ``max_levels`` distinct values."""
        names = self.columns_of(ColumnType.CATEGORICAL, ColumnType.BOOLEAN)
        return [n for n in names if max_levels is None or self.schema[n].n_unique <= max_levels]

    def feature_columns(self) -> list[str]:
        """Every column a model could learn from: not the target, the time column, an identifier,
        or a column that is constant or empty."""
        unusable = (ColumnType.IDENTIFIER, ColumnType.CONSTANT, ColumnType.EMPTY)
        declared = (self.task.target, self.task.time)
        return [
            n for n, c in self.schema.items() if c.inferred not in unusable and n not in declared
        ]
