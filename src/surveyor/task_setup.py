"""Builds a ``TaskSpec`` and checks it against the data (SPEC-02 4.1)."""

from __future__ import annotations

import warnings
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pydantic import ValidationError

from surveyor._version import __version__
from surveyor.config import SurveyConfig, unknown_key_error
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.schema import ColumnSchema, ColumnType
from surveyor.core.task import SUPPORTED_TASKS, TASKS, TaskSpec, TaskType
from surveyor.profile import NUMERIC, hashable, is_text, numeric_values, parse_dates

if TYPE_CHECKING:
    Column = pd.Series[Any]

MAX_CLASSES = 1000
_PARSED = 0.9
"""Share of the values that must read as a number or a date, as in SPEC-01 4.2."""


def build_task(task: str | TaskSpec | Mapping[str, Any], **shortcuts: Any) -> TaskSpec:
    """One ``TaskSpec`` from a task name, a dict or a ``TaskSpec``. Shortcuts that are not None
    replace its fields."""
    if isinstance(task, TaskSpec):
        fields = task.model_dump()
    elif isinstance(task, Mapping):
        fields = dict(task)
    else:
        fields = {"type": task}
    fields.update({k: v for k, v in shortcuts.items() if v is not None})
    fields.pop("subtype", None)  # only the data can say
    for key in fields:
        if key not in TaskSpec.model_fields:
            raise InputError(
                unknown_key_error(str(key), TaskSpec.model_fields, "task field").message,
                code=ErrorCode.INVALID_TASK,
                hint=f"Use one of: {', '.join(TaskSpec.model_fields)}.",
            )
    valid = [t.value for t in TaskType]
    if fields.get("type", "any") not in valid:
        raise _invalid(
            f"Unknown task {fields['type']!r}.", f"Use one of: {', '.join(valid)}.", valid=valid
        )
    try:
        spec = TaskSpec.model_validate(fields)
    except ValidationError as exc:
        first = exc.errors()[0]
        field = str(first["loc"][0]) if first["loc"] else "task"
        raise _invalid(
            f"Bad value for {field!r} in the task: {first['msg']}.",
            f"Correct {field!r} and run again.",
        ) from None
    if spec.type not in SUPPORTED_TASKS:
        supported = sorted(t.value for t in SUPPORTED_TASKS)
        raise _invalid(
            f"Task {spec.type.value!r} is not supported by Surveyor {__version__}.",
            f"Use one of: {', '.join(supported)}.",
            supported=supported,
        )
    for needed in TASKS[spec.type].required:
        if not getattr(spec, needed):
            raise _invalid(
                f"The task {spec.type.value!r} needs a {needed}.",
                f"Name it with {needed}=... in Python or --{needed} on the command line.",
            )
    roles: dict[str, str] = {}
    for role, name in spec.columns():
        if role != "text" and name in roles:
            raise _invalid(
                f"The column {name!r} is both {roles[name]} and {role}.",
                "Give each column one role.",
            )
        roles[name] = role
    return spec


def check_columns(spec: TaskSpec, df: pd.DataFrame) -> None:
    for role, name in spec.columns():
        if name not in df.columns:
            raise InputError(
                f"The {role} column {name!r} is not in the data.",
                code=ErrorCode.TARGET_NOT_FOUND if role == "target" else ErrorCode.COLUMN_NOT_FOUND,
                hint="Use one of the column names in details.columns.",
                details={"columns": [str(c) for c in df.columns]},
            )


def check_checked_columns(names: list[str], df: pd.DataFrame) -> None:
    """A misspelt name would leave the column a suspect without saying why."""
    for name in names:
        if name not in df.columns:
            raise InputError(
                f"The checked column {name!r} is not in the data.",
                code=ErrorCode.COLUMN_NOT_FOUND,
                hint="Use one of the column names in details.columns.",
                details={"columns": [str(c) for c in df.columns]},
            )


def check_task(
    spec: TaskSpec, df: pd.DataFrame, schema: Mapping[str, ColumnSchema], config: SurveyConfig
) -> tuple[TaskSpec, list[str]]:
    """The task with its subtype filled in, and warnings. Raises ``InputError`` when the data
    can't serve the task."""
    notes: list[str] = []
    if spec.time is not None and not _is_time(df[spec.time], schema[spec.time]):
        raise _invalid(
            f"The time column {spec.time!r} does not hold dates, times or numbers.",
            "Choose a column with dates, or fix the date format.",
        )
    if spec.target is None:
        return spec, notes
    if spec.type is TaskType.CLASSIFICATION:
        return _check_classes(spec, df[spec.target], schema[spec.target], notes), notes
    if spec.type is TaskType.REGRESSION:
        _check_numbers(spec.target, df[spec.target], config, notes)
    if spec.type is TaskType.FORECASTING:
        _check_numbers(spec.target, df[spec.target], config, notes)
        return _with_frequency(spec, df, config, notes), notes
    return spec, notes


def _with_frequency(
    spec: TaskSpec, df: pd.DataFrame, config: SurveyConfig, notes: list[str]
) -> TaskSpec:
    """The task with the frequency and the season length that the checks will use."""
    from surveyor.timeseries.panel import settle  # the panel imports the profile, as this does

    frequency, season, _, source = settle(df, spec, config)
    if frequency.irregular:
        notes.append(
            f"No calendar frequency fits the time column {spec.time!r}. The most common step, "
            f"{frequency.label}, is used: name the frequency in the task if you know it."
        )
    if source == "detected" and season > 1:
        notes.append(
            f"The time column counts steps, so the season length of {season} was read from the "
            "series itself. Set [timeseries] season_length if you know it."
        )
    return spec.model_copy(
        update={"frequency": frequency.label, "season_length": season, "season_length_from": source}
    )


def _check_classes(
    spec: TaskSpec, column: Column, info: ColumnSchema, notes: list[str]
) -> TaskSpec:
    if info.n_unique < 2:
        raise _invalid(
            f"The target {spec.target!r} has {info.n_unique} distinct values, and classification "
            "needs at least 2.",
            "Choose another target column.",
        )
    if info.n_unique > MAX_CLASSES:
        raise _invalid(
            f"The target {spec.target!r} has {info.n_unique:,} distinct values, and "
            f"classification allows at most {MAX_CLASSES:,}.",
            "Use the task 'regression' if the target is a number, or group its values first.",
        )
    if info.inferred is ColumnType.NUMERIC_CONTINUOUS:
        notes.append(
            f"The target {spec.target!r} looks like a measured number with {info.n_unique:,} "
            "distinct values. The task 'regression' may fit better."
        )
    if spec.positive_label is not None:
        labels = class_codes(column)[1]
        if len(labels) != 2 or spec.positive_label not in labels:
            raise _invalid(
                "The positive label must be one of the two classes of the target.",
                "Check the spelling, or leave it out.",
                n_classes=len(labels),
            )
    return spec.model_copy(update={"subtype": "binary" if info.n_unique == 2 else "multiclass"})


def _check_numbers(name: str, column: Column, config: SurveyConfig, notes: list[str]) -> None:
    present = column.dropna()
    numbers = numeric_values(present, config.io.thousands) if _can_be_number(column) else None
    if numbers is None or (len(numbers) and numbers.notna().mean() < _PARSED):
        raise _invalid(
            f"The target {name!r} is not a number, and regression needs one.",
            "Use the task 'classification', or choose another target column.",
        )
    if is_text(column) and len(numbers):
        lost = int(numbers.isna().sum())
        notes.append(
            f"The target {name!r} holds numbers stored as text. They were converted"
            + (f", and {lost:,} that could not be read count as missing." if lost else ".")
        )


def _can_be_number(column: Column) -> bool:
    return is_text(column) or (
        pd.api.types.is_numeric_dtype(column.dtype)
        or pd.api.types.is_timedelta64_dtype(column.dtype)
    )


def _is_time(column: Column, info: ColumnSchema) -> bool:
    if info.inferred is ColumnType.DATETIME or info.inferred in NUMERIC:
        return True
    present = column.dropna()
    if present.empty or pd.api.types.is_datetime64_any_dtype(column.dtype):
        return True
    if pd.api.types.is_bool_dtype(column.dtype):
        return False
    if pd.api.types.is_numeric_dtype(column.dtype):  # a constant or an index of steps
        return True
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = parse_dates(present.astype(str))
        except (ValueError, TypeError, OverflowError, AttributeError):
            return False
    return bool(parsed.notna().mean() >= _PARSED)


def class_codes(column: Column) -> tuple[npt.NDArray[np.int64], list[str]]:
    """A code per row (-1 where the class is missing) and the class labels as text, sorted.

    Labels that read the same, such as ``1`` and ``1.0``, are one class.
    """
    values = hashable(column)
    codes, found = pd.factorize(values)
    texts = [_label(v) for v in found]
    labels = sorted(set(texts))
    place = {text: i for i, text in enumerate(labels)}
    lookup = np.array([place[t] for t in texts] + [-1], dtype=np.int64)  # -1 finds the last one
    return lookup[codes], labels


def _label(value: Any) -> str:
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _invalid(message: str, hint: str, **details: Any) -> InputError:
    return InputError(message, code=ErrorCode.INVALID_TASK, hint=hint, details=details)
