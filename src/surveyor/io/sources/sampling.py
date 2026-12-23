"""Which rows of a large table are loaded (SPEC-09 4.6).

The filter is one SQL expression, so that a SQL warehouse and Spark keep the same rows:

    pmod(xxhash64(<seed>, `c1`, ..., `ck`), 1000000) < <threshold>

Rows with equal values get the same hash. Copies of a row are kept or dropped together, and with
group columns a whole group is.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.task import TaskSpec, TaskType

BUCKETS = 1_000_000
NONE = "none"
HASH_ROWS = "hash_rows"
HASH_GROUPS = "hash_groups"


@dataclass(frozen=True)
class SamplingPlan:
    method: str
    columns: tuple[str, ...] = ()
    """The columns that are hashed."""
    threshold: int = BUCKETS
    """Rows whose hash bucket is below this are loaded."""

    @property
    def sampled(self) -> bool:
        return self.method != NONE


def quote(name: str) -> str:
    """A column or table part as a quoted SQL name."""
    return "`" + name.replace("`", "``") + "`"


def plan(
    total_rows: int, max_rows: int, task: TaskSpec | None, columns: Sequence[str]
) -> SamplingPlan:
    """Decide how to load ``total_rows`` rows when at most ``max_rows`` are wanted.

    ``columns`` are the columns that will be loaded and can be hashed.
    """
    if total_rows <= max_rows:
        return SamplingPlan(NONE)
    threshold = math.floor(max_rows / total_rows * BUCKETS)
    groups = tuple(g for g in (task.groups if task else []) if g in columns)
    if groups:
        return SamplingPlan(HASH_GROUPS, groups, threshold)
    if task is not None and task.type is TaskType.FORECASTING:
        raise InputError(
            f"The table has {total_rows:,} rows, more than the {max_rows:,} that Surveyor loads, "
            "and a series for forecasting cannot be sampled by rows.",
            code=ErrorCode.TOO_LARGE_FOR_TASK,
            hint="Survey a view with a shorter time window or a coarser frequency, or name the "
            "column that identifies each series with groups, so that whole series are sampled.",
            details={"total_rows": total_rows, "max_load_rows": max_rows},
        )
    return SamplingPlan(HASH_ROWS, tuple(columns), threshold)


def filter_expression(plan: SamplingPlan, seed: int) -> str | None:
    """The SQL condition that keeps the sampled rows, or None when every row is loaded."""
    if not plan.sampled:
        return None
    names = ", ".join(quote(name) for name in plan.columns)
    return f"pmod(xxhash64({int(seed)}, {names}), {BUCKETS}) < {int(plan.threshold)}"
