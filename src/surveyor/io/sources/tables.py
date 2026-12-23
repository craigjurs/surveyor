"""Column types of a warehouse table, and what they become in pandas (SPEC-09 4.5)."""

from __future__ import annotations

import re
from collections.abc import Sequence

import pandas as pd

from surveyor.core.errors import ErrorCode, InputError

Described = list[tuple[str, str]]
"""``(column name, SQL type)`` in table order."""

LEFT_OUT = ("array", "map", "struct", "variant", "binary", "object", "interval", "void")
"""Types that have no plain value for each row. Columns of these types are not loaded."""
MAX_EXACT_DIGITS = 15
_BASE = re.compile(r"[a-z_]+")
_PRECISION = re.compile(r"\(\s*(\d+)")


def base_type(sql_type: str) -> str:
    """``decimal(10,2)`` -> ``decimal``, ``ARRAY<INT>`` -> ``array``."""
    match = _BASE.match(sql_type.strip().lower())
    return match.group(0) if match else ""


def usable(described: Described, wanted: Sequence[str] | None) -> tuple[Described, list[str]]:
    """The columns to load, and a warning that lists the ones left out for their type."""
    if wanted is not None:
        known = {name for name, _ in described}
        missing = [name for name in wanted if name not in known]
        if missing:
            raise InputError(
                f"The table has no column {missing[0]!r}.",
                code=ErrorCode.COLUMN_NOT_FOUND,
                hint="Check the spelling. Column names are case sensitive here.",
                details={"column": missing[0]},
            )
        described = [(name, kind) for name, kind in described if name in set(wanted)]
    kept = [(name, kind) for name, kind in described if base_type(kind) not in LEFT_OUT]
    dropped = [(name, kind) for name, kind in described if base_type(kind) in LEFT_OUT]
    notes = []
    if dropped:
        listed = ", ".join(f"{name} ({base_type(kind)})" for name, kind in dropped)
        notes.append(
            f"{len(dropped)} column(s) were not loaded, because their type has no single value "
            f"for each row: {listed}."
        )
    return kept, notes


def coerce(frame: pd.DataFrame, kept: Described) -> tuple[pd.DataFrame, list[str]]:
    """Decimals become floats, and dates and timestamps become datetimes."""
    notes = []
    out = frame.copy(deep=False)
    for name, kind in kept:
        if name not in out.columns:
            continue
        base, column = base_type(kind), out[name]
        if base in ("decimal", "dec", "numeric"):
            if column.dtype == object:
                out[name] = column.map(lambda v: None if v is None else float(v)).astype("float64")
            digits = _PRECISION.search(kind)
            if digits and int(digits.group(1)) > MAX_EXACT_DIGITS:
                notes.append(
                    f"Column {name!r} is {kind.lower()}. It was read as a 64-bit float, which "
                    f"keeps about {MAX_EXACT_DIGITS} digits."
                )
        elif base in ("date", "timestamp", "timestamp_ntz", "timestamp_ltz"):
            if not pd.api.types.is_datetime64_any_dtype(column.dtype):
                column = pd.to_datetime(column, errors="coerce", utc=base != "date")
            if getattr(column.dtype, "tz", None) is not None:
                column = column.dt.tz_convert("UTC").dt.tz_localize(None)
            out[name] = column
        elif base == "boolean" and column.dtype == object and not column.isna().any():
            out[name] = column.astype(bool)
    return out, notes
