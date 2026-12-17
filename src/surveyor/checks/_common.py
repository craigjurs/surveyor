"""Small helpers that several checks use."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import pandas as pd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.profile import numeric_values

if TYPE_CHECKING:
    Column = pd.Series[Any]


def numeric_column(ctx: SurveyContext, name: str) -> Column:
    """One column as float64, whatever its stored type. Computed once per survey."""
    return ctx.cache.get_or_compute(
        f"{cache_keys.NUMERIC}:{name}",
        lambda: numeric_values(ctx.data[name], ctx.config.io.thousands),
    )


def sample_note(ctx: SurveyContext, sample: pd.DataFrame) -> dict[str, Any]:
    """The evidence keys that SPEC-00 4.4 asks for when a check looked at a sample."""
    if len(sample) == len(ctx.data):
        return {}
    return {"sampled": True, "sample_rows": len(sample), "total_rows": len(ctx.data)}


def name_list(names: Sequence[str], limit: int = 5) -> str:
    shown = ", ".join(names[:limit])
    return f"{shown} and {len(names) - limit} more" if len(names) > limit else shown


def count(n: int, noun: str) -> str:
    """``1 row``, ``2 rows``."""
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


def percent(share: float) -> str:
    """A share as text that never rounds a small problem down to 0% or up to 100%."""
    if 0 < share < 0.001:
        return "under 0.1%"
    if 0.999 < share < 1:
        return "over 99.9%"
    return f"{share:.1%}"
