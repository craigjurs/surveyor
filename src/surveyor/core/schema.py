"""What the profiler says about each column (SPEC-01 4.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ColumnType(str, Enum):
    NUMERIC_CONTINUOUS = "numeric_continuous"
    NUMERIC_DISCRETE = "numeric_discrete"
    BOOLEAN = "boolean"
    CATEGORICAL = "categorical"
    DATETIME = "datetime"
    TEXT = "text"
    IDENTIFIER = "identifier"
    CONSTANT = "constant"
    EMPTY = "empty"


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    dtype: str
    inferred: ColumnType
    n_missing: int = 0
    missing_rate: float = 0.0
    n_unique: int = 0
    """Distinct values, not counting missing."""
    unique_ratio: float = 0.0
    """``n_unique`` over the number of values that are not missing."""
    overridden: bool = False
    notes: list[str] = field(default_factory=list)
