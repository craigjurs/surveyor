"""Works out what kind of thing each column is (SPEC-01 4.2), and ``profile_data()``."""

from __future__ import annotations

import re
import warnings
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pydantic import BaseModel

from surveyor import io
from surveyor.config import SurveyConfig, load_config
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.evidence import RARE_LABEL, mask_rare_labels
from surveyor.core.rng import child_generator
from surveyor.core.schema import ColumnSchema, ColumnType

if TYPE_CHECKING:
    Column = pd.Series[Any]

NUMBERS_AS_TEXT = "numbers stored as text"
LEADING_ZEROS = "leading zeros: kept as text"
THOUSANDS = "numbers with thousands separators: kept as text"
LOW_CARDINALITY = "low-cardinality integer: may be categorical"
REPEATING_KEY = "key column: values repeat"

NUMERIC = (ColumnType.NUMERIC_CONTINUOUS, ColumnType.NUMERIC_DISCRETE)

_BOOLEAN_PAIRS = tuple(
    frozenset(pair)
    for pair in (("0", "1"), ("true", "false"), ("t", "f"), ("yes", "no"), ("y", "n"))
)
_ID_NAME = re.compile(r"(^id$|_id$|^id_|uuid|key$|index|^unnamed: \d+$)", re.IGNORECASE)
_KEY_NAME = re.compile(r"(^id$|_id$|^id_|uuid|^key$|_key$)", re.IGNORECASE)
_ROW_NUMBER_NAME = re.compile(r"(index|^unnamed: \d+$)", re.IGNORECASE)
_LEADING_ZERO = r"\s*[+-]?0\d"
_WITH_THOUSANDS = r"\s*[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*$"
_DATE_SAMPLE = 1000


def is_row_key_name(name: str) -> bool:
    """Whether a column name marks a key or a row number (SPEC-01 section 4.1, rule 5)."""
    return bool(_KEY_NAME.search(name) or _ROW_NUMBER_NAME.search(name))


# ---------------------------------------------------------------- reading values


def is_text(column: Column) -> bool:
    """Whether the column holds Python objects or strings, so its values need parsing."""
    dtype = column.dtype
    return bool(pd.api.types.is_object_dtype(dtype) or pd.api.types.is_string_dtype(dtype)) and (
        not isinstance(dtype, pd.CategoricalDtype)
    )


def parse_numbers(text: Column, thousands: str | None = None) -> Column:
    """Text as float64, with NaN where a value is not a number."""
    if thousands:
        text = text.str.replace(thousands, "", regex=False)
    return pd.to_numeric(text, errors="coerce").astype("float64")


def numeric_values(column: Column, thousands: str | None = None) -> Column:
    """Any column as float64. Durations become seconds. What is not a number becomes NaN."""
    if pd.api.types.is_timedelta64_dtype(column.dtype):
        return column.dt.total_seconds().astype("float64")
    if pd.api.types.is_numeric_dtype(column.dtype):
        values = column.to_numpy(dtype="float64", na_value=np.nan)
        return pd.Series(values, index=column.index, name=column.name)
    present = column.dropna()
    return parse_numbers(_as_text(present), thousands).reindex(column.index)


def _as_text(values: Column) -> Column:
    return pd.Series([str(v) for v in values], index=values.index, dtype=object)


def hashable(column: Column) -> Column:
    """The column itself, or its text form when it holds lists or dicts."""
    if column.dtype != object:
        return column
    try:
        set(column)
    except TypeError:
        return column.map(repr, na_action="ignore")
    return column


def draw(values: Column, size: int, rng: np.random.Generator) -> Column:
    """At most ``size`` values, picked at random and kept in row order."""
    if len(values) <= size:
        return values
    return values.iloc[np.sort(rng.choice(len(values), size=size, replace=False))]


# ---------------------------------------------------------------- inference


def infer_schema(
    df: pd.DataFrame,
    overrides: Mapping[str, ColumnType | str] | None = None,
    config: SurveyConfig | None = None,
) -> dict[str, ColumnSchema]:
    """One ``ColumnSchema`` per column. ``overrides`` default to the ones in ``config``.

    Column names must be unique text, as ``surveyor.io.unique_names`` makes them.
    """
    config = config or SurveyConfig()
    chosen = check_overrides(config.schema_overrides if overrides is None else overrides, df)
    return {str(name): _profile_column(df[name], chosen.get(str(name)), config) for name in df}


def check_overrides(
    overrides: Mapping[str, ColumnType | str], df: pd.DataFrame
) -> dict[str, ColumnType]:
    names = [str(c) for c in df.columns]
    for name in overrides:
        if name not in names:
            raise InputError(
                f"The schema override names a column {name!r} that is not in the data.",
                code=ErrorCode.COLUMN_NOT_FOUND,
                hint="Use one of the column names in details.columns.",
                details={"columns": names},
            )
    return dict(SurveyConfig.model_validate({"schema": dict(overrides)}).schema_overrides)


def _profile_column(
    column: Column, override: ColumnType | None, config: SurveyConfig
) -> ColumnSchema:
    column = hashable(column)
    present = column.dropna()
    n_unique = int(present.nunique())
    notes: list[str] = []
    inferred = override or _infer(present, n_unique, config, notes)
    n_missing = len(column) - len(present)
    return ColumnSchema(
        name=str(column.name),
        dtype=str(column.dtype),
        inferred=inferred,
        n_missing=n_missing,
        missing_rate=n_missing / len(column) if len(column) else 0.0,
        n_unique=n_unique,
        unique_ratio=n_unique / len(present) if len(present) else 0.0,
        overridden=override is not None,
        notes=notes,
    )


def _infer(values: Column, n_unique: int, config: SurveyConfig, notes: list[str]) -> ColumnType:
    """The ordered rules of SPEC-01 4.2. ``values`` has no missing values."""
    if len(values) == 0:
        return ColumnType.EMPTY
    if n_unique <= 1:
        return ColumnType.CONSTANT
    dtype = values.dtype
    if n_unique == 2 and frozenset(_token(v) for v in values.unique()) in _BOOLEAN_PAIRS:
        return ColumnType.BOOLEAN
    if pd.api.types.is_datetime64_any_dtype(dtype) or isinstance(dtype, pd.PeriodDtype):
        return ColumnType.DATETIME
    if isinstance(dtype, pd.CategoricalDtype):
        return ColumnType.CATEGORICAL
    if pd.api.types.is_timedelta64_dtype(dtype):
        return ColumnType.NUMERIC_CONTINUOUS
    if pd.api.types.is_numeric_dtype(dtype):
        return _numeric_type(values, n_unique, len(values), notes)
    return _text_type(values, n_unique, config, notes)


def _token(value: Any) -> str:
    """``1``, ``1.0`` and ``"1"`` all read as ``1``: a gap turns whole numbers into floats."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value).strip().lower()


def _numeric_type(numbers: Column, n_unique: int, n: int, notes: list[str]) -> ColumnType:
    if _is_whole(numbers):
        name = str(numbers.name)
        if n_unique > 20 and _KEY_NAME.search(name):
            if n_unique / n < 0.99:
                notes.append(REPEATING_KEY)
            return ColumnType.IDENTIFIER
        if n_unique <= max(20, 0.05 * n):
            if n_unique <= 20:
                notes.append(LOW_CARDINALITY)
            return ColumnType.NUMERIC_DISCRETE
        if (
            n_unique / n >= 0.99
            and _ROW_NUMBER_NAME.search(name)
            and (numbers.is_monotonic_increasing or numbers.is_monotonic_decreasing)
        ):
            return ColumnType.IDENTIFIER
    return ColumnType.NUMERIC_CONTINUOUS


def _is_whole(numbers: Column) -> bool:
    if pd.api.types.is_integer_dtype(numbers.dtype):
        return True
    values = numbers.to_numpy(dtype="float64")
    return bool(np.isfinite(values).all() and (values == np.round(values)).all())


def _text_type(values: Column, n_unique: int, config: SurveyConfig, notes: list[str]) -> ColumnType:
    rng = child_generator(config.seed, f"profile:{values.name}")
    sample = draw(values, config.profile.max_rows, rng)
    text = _as_text(sample)
    numbers = parse_numbers(text, config.io.thousands)
    is_number = numbers.notna()
    separated = text.str.match(_WITH_THOUSANDS)

    if _looks_like_dates(text, is_number | separated, rng):
        return ColumnType.DATETIME
    if is_number.mean() >= 0.9:
        if text[is_number].str.match(_LEADING_ZERO).mean() > 0.1:
            notes.append(LEADING_ZEROS)
        else:
            if any(isinstance(v, str) for v in sample):
                notes.append(NUMBERS_AS_TEXT)
            found = numbers[is_number].rename(str(values.name))
            return _numeric_type(found, n_unique, len(values), notes)
    elif separated.any() and (is_number | separated).mean() >= 0.9:
        notes.append(THOUSANDS)

    if text.map(lambda v: len(v.split())).mean() >= 5 or text.str.len().mean() >= 50:
        return ColumnType.TEXT
    if n_unique / len(values) >= 0.95 and len(values) >= 50:
        return ColumnType.IDENTIFIER
    return ColumnType.CATEGORICAL


_PANDAS_2 = int(pd.__version__.split(".")[0]) >= 2


def parse_dates(values: Column) -> Column:
    """Dates read one value at a time, so a column may mix formats. Bad values become ``NaT``.

    pandas 2 needs ``format="mixed"`` for this. pandas 1.5 does it without the option and doesn't
    know the word.
    """
    if _PANDAS_2:
        return pd.to_datetime(values, errors="coerce", format="mixed", utc=True)
    return pd.to_datetime(values, errors="coerce", utc=True)


def _looks_like_dates(text: Column, is_number: Column, rng: np.random.Generator) -> bool:
    some = draw(text, _DATE_SAMPLE, rng)
    if is_number[some.index].mean() >= 0.5:
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = parse_dates(some)
        except (ValueError, TypeError, OverflowError, AttributeError):
            # pandas 2.0 raises AttributeError for a weekday and a time, such as "Thu 20:00".
            return False
    return bool(parsed.notna().mean() >= 0.95)


# ---------------------------------------------------------------- profile_data()

_TARGET_NAME = re.compile(
    r"target|label|class|outcome|churn|default|price|sales|amount|(?<![a-z0-9])y(?![a-z0-9])",
    re.IGNORECASE,
)
_MANY_TIMES = 10
"""A group column's typical value shows up at this many timestamps or more."""
TOP_LABELS = 5


class Candidate(BaseModel):
    name: str
    reason: str


class Candidates(BaseModel):
    """Hints about what each column could be used for. They are never decisions."""

    target: list[Candidate] = []
    time: list[Candidate] = []
    groups: list[Candidate] = []
    text: list[Candidate] = []


class ColumnProfile(BaseModel):
    name: str
    dtype: str
    inferred: ColumnType
    n_missing: int
    missing_rate: float
    n_unique: int
    unique_ratio: float
    overridden: bool
    notes: list[str]
    top_labels: dict[str, int] | None = None
    """Most common labels of a categorical or boolean column, with their row counts."""


class DataProfile(BaseModel):
    n_rows: int
    n_columns: int
    source: str | None
    loader: str
    encoding: str | None
    columns: list[ColumnProfile]
    warnings: list[str]
    candidates: Candidates
    # Filled for every source. They differ from n_rows only when a large table was sampled.
    total_rows: int | None = None
    sample_fraction: float = 1.0
    sampling_method: str = "none"
    table_version: int | None = None


def profile_data(
    data: Any,
    schema: Mapping[str, str] | None = None,
    config: SurveyConfig | Mapping[str, Any] | str | Path | None = None,
    table_version: int | None = None,
) -> DataProfile:
    """Load the data and infer the column types. No check runs.

    ``data`` is anything ``survey()`` takes. ``schema`` overrides inferred types, for example
    ``{"zip": "categorical"}``.
    """
    settings = load_config(config, {"schema": dict(schema)} if schema else None)
    loaded, info = io.resolve(data, config=settings, version=table_version)
    frame, renamed = named_frame(loaded)
    columns = infer_schema(frame, config=settings)
    return DataProfile(
        n_rows=len(frame),
        n_columns=frame.shape[1],
        source=info.source_ref,
        loader=info.loader,
        encoding=info.encoding,
        columns=[
            ColumnProfile(**vars(c), top_labels=_top_labels(frame[c.name], c, settings))
            for c in columns.values()
        ],
        warnings=info.warnings + renamed,
        candidates=find_candidates(frame, columns, settings),
        total_rows=info.total_rows,
        sample_fraction=info.sample_fraction,
        sampling_method=info.sampling_method,
        table_version=info.table_version,
    )


def named_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """The same data with unique text column names and rows numbered from 0, and a warning for
    each name that repeated."""
    names, notes = io.unique_names(df.columns)
    if list(df.columns) != names:
        df = df.set_axis(names, axis=1)
    rows = pd.RangeIndex(len(df))
    if not (isinstance(df.index, pd.RangeIndex) and df.index.equals(rows)):
        df = df.set_axis(rows, axis=0)  # checks pick rows by label, so labels must be unique
    return df, notes


def _top_labels(column: Column, info: ColumnSchema, config: SurveyConfig) -> dict[str, int] | None:
    if info.inferred not in (ColumnType.CATEGORICAL, ColumnType.BOOLEAN):
        return None
    counts = hashable(column).value_counts().head(TOP_LABELS)
    shown = mask_rare_labels(counts.to_dict(), config.privacy.min_label_count)
    shown.pop(RARE_LABEL, None)
    return shown


def find_candidates(
    df: pd.DataFrame, schema: Mapping[str, ColumnSchema], config: SurveyConfig
) -> Candidates:
    out = Candidates()
    unusable = (ColumnType.IDENTIFIER, ColumnType.CONSTANT, ColumnType.EMPTY)
    last = next(reversed(list(schema)), None)
    for name, info in schema.items():
        if info.inferred is ColumnType.DATETIME:
            out.time.append(Candidate(name=name, reason="Its values are dates or times."))
        elif info.inferred is ColumnType.TEXT:
            out.text.append(Candidate(name=name, reason="Its values are long free text."))
        if info.inferred in unusable:
            continue
        if _TARGET_NAME.search(name):
            out.target.append(Candidate(name=name, reason="Its name suggests an outcome."))
        elif name == last:
            out.target.append(Candidate(name=name, reason="It is the last column."))
    if out.time:
        out.groups = _group_candidates(df, schema, out.time[0].name, config)
    return out


def _group_candidates(
    df: pd.DataFrame, schema: Mapping[str, ColumnSchema], time: str, config: SurveyConfig
) -> list[Candidate]:
    rows = np.arange(len(df))
    if len(rows) > config.profile.max_rows:
        rng = child_generator(config.seed, "profile:groups")
        rows = np.sort(rng.choice(len(df), size=config.profile.max_rows, replace=False))
    found = []
    for name, info in schema.items():
        whole_id = info.inferred is ColumnType.NUMERIC_DISCRETE and _ID_NAME.search(name)
        if not (whole_id or info.inferred in (ColumnType.IDENTIFIER, ColumnType.CATEGORICAL)):
            continue
        pairs = pd.DataFrame(
            {"group": hashable(df[name]).to_numpy()[rows], "time": df[time].to_numpy()[rows]}
        ).dropna()
        times = pairs.drop_duplicates().groupby("group", observed=True).size()
        if len(times) >= 2 and times.median() >= _MANY_TIMES:
            reason = (
                f"Each value appears at about {int(times.median()):,} different times in {time!r}."
            )
            found.append(Candidate(name=name, reason=reason))
    return found


def as_float_matrix(columns: list[Column]) -> npt.NDArray[np.float64]:
    """Numeric columns side by side, with infinity as missing."""
    matrix = np.column_stack([c.to_numpy(dtype="float64") for c in columns])
    matrix[~np.isfinite(matrix)] = np.nan
    return matrix
