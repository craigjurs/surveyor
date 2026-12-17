"""Make evidence safe to serialise and safe to share (SPEC-00 4.2 and R-00.23)."""

from __future__ import annotations

import math
import re
from collections.abc import Hashable, Mapping
from typing import Any

import numpy as np
import pandas as pd
from pydantic import JsonValue

JSONValue = JsonValue
"""Recursive alias of None, bool, int, float, str, list and dict."""

RARE_LABEL = "<rare>"
REDACTED = "<redacted>"
SIGNIFICANT_FIGURES = 6


def round_sig(x: float, figures: int = SIGNIFICANT_FIGURES) -> float:
    return float(f"{x:.{figures}g}")


def clean_evidence(evidence: Mapping[str, Any]) -> dict[str, JSONValue]:
    """Convert numpy types, round floats to 6 significant figures and replace NaN and infinity.

    A non-finite number becomes ``None`` and a sibling key ``<name>_note`` says why. Inside a list
    there is no name, so the note goes next to the closest named parent.
    """
    out: dict[str, JSONValue] = {}
    notes: dict[str, str] = {}
    for raw_key, value in evidence.items():
        key = str(raw_key)
        problems: list[str] = []
        out[key] = _clean(value, "", problems)
        if problems:
            notes[f"{key}_note"] = _note(problems)
    for key, note in notes.items():
        out.setdefault(key, note)
    return out


def _note(problems: list[str]) -> str:
    if problems[0].startswith("value"):
        return problems[0]
    shown = "; ".join(problems[:5])
    more = f"; and {len(problems) - 5} more" if len(problems) > 5 else ""
    return f"non-finite values replaced by null: {shown}{more}"


def _clean(value: Any, where: str, problems: list[str]) -> JSONValue:
    if value is None:
        return None
    if isinstance(value, str):
        return str(value)
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if math.isfinite(number):
            return round_sig(number)
        kind = "not a number" if math.isnan(number) else "infinite"
        problems.append(f"{where} was {kind}" if where else f"value was {kind}")
        return None
    if isinstance(value, np.ndarray):
        return _clean(value.tolist(), where, problems)
    if isinstance(value, Mapping):
        return clean_evidence(value)
    if isinstance(value, (list, tuple)):
        return [_clean(item, f"{where}[{i}]", problems) for i, item in enumerate(value)]
    raise TypeError(f"evidence cannot hold a value of type {type(value).__name__}")


def mask_rare_labels(counts: Mapping[Hashable, int], min_count: int) -> dict[str, int]:
    """Counts per category label, with labels seen in fewer than ``min_count`` rows merged into
    ``"<rare>"``. Every check that shows category labels must use this."""
    out: dict[str, int] = {}
    rare = 0
    for label, count in counts.items():
        if count < min_count:
            rare += int(count)
        else:
            key = str(label)
            out[key] = out.get(key, 0) + int(count)
    if rare:
        out[RARE_LABEL] = out.get(RARE_LABEL, 0) + rare
    return out


_QUOTED = re.compile(r"'([^']*)'|\"([^\"]*)\"")
_NUMBER = re.compile(r"(?<![\w.])-?\d{3,}(?:\.\d+)?(?![\w.])")


def redact_message(message: str, data: pd.DataFrame) -> str:
    """Remove cell values from an exception message.

    Libraries quote data in their errors (``could not convert string to float: 'Jane Doe'``), and
    R-00.23 keeps raw values out of reports. Every text or whole-number cell value of three or more
    characters goes first. Then any other quoted text goes, unless it is a column name.
    """
    numbers = set(_NUMBER.findall(message))
    found: set[str] = set()
    for i in range(data.shape[1]):
        column = data.iloc[:, i]
        if pd.api.types.is_integer_dtype(column.dtype):
            present = {str(v) for v in column.dropna().unique()} if numbers else set()
            found |= numbers & present
        elif not (
            pd.api.types.is_numeric_dtype(column.dtype)
            or pd.api.types.is_datetime64_any_dtype(column.dtype)
        ):
            for value in {str(v) for v in column.dropna()}:
                if len(value) >= 3:
                    found |= {form for form in (value, repr(value)[1:-1]) if form in message}
    for value in sorted(found, key=len, reverse=True):
        message = message.replace(value, REDACTED)

    names = {str(c) for c in data.columns}

    def quoted(match: re.Match[str]) -> str:
        inner = match.group(1) if match.group(1) is not None else match.group(2)
        return match.group(0) if inner in names else f"'{REDACTED}'"

    return _QUOTED.sub(quoted, message)
