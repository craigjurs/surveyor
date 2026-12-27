"""Turns the surveyed data into what the quick models need (SPEC-02 4.4)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.schema import ColumnType
from surveyor.core.task import TaskType
from surveyor.profile import NUMERIC, hashable, numeric_values
from surveyor.task_setup import class_codes
from surveyor.timeseries.timing import parse_time

if TYPE_CHECKING:
    Column = pd.Series[Any]

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.int64]

CATEGORICAL = (ColumnType.CATEGORICAL, ColumnType.BOOLEAN)
MAX_LEVELS = 255
"""HistGradientBoosting takes at most this many levels per categorical feature."""


@dataclass(frozen=True)
class ModelData:
    x: Floats
    """Rows with a target by features. NaN is missing. Categories are codes from 0."""
    names: list[str]
    categorical: npt.NDArray[np.bool_]
    y: Floats
    """The target: a number, or a class code for classification."""
    labels: list[str] | None
    """Class labels by code, or None for regression."""
    groups: Ints | None
    rows: npt.NDArray[np.intp]
    """Positions of these rows in ``ctx.data``."""
    time: Floats | None = None
    """When the task has a time column: the time of each row as a number that grows with time,
    NaN where it can't be read. The folds then run forward in time (SPEC-05 R-05.20)."""

    @property
    def n_classes(self) -> int:
        return 0 if self.labels is None else len(self.labels)

    def columns(self, index: Sequence[int]) -> ModelData:
        """The same rows with only these features."""
        chosen = list(index)
        return replace(
            self,
            x=self.x[:, chosen],
            names=[self.names[i] for i in chosen],
            categorical=self.categorical[chosen],
        )


def model_features(ctx: SurveyContext) -> list[str]:
    """Numeric, categorical and boolean features. Text, dates and identifiers stay out."""
    usable = (*NUMERIC, *CATEGORICAL)
    return [name for name in ctx.feature_columns() if ctx.schema[name].inferred in usable]


def target_values(ctx: SurveyContext, frame: pd.DataFrame) -> tuple[Floats, list[str] | None]:
    """The target of these rows as numbers or class codes, with NaN where it is missing."""
    assert ctx.task.target is not None
    column = frame[ctx.task.target]
    if ctx.task.type is TaskType.CLASSIFICATION:
        codes, labels = class_codes(column)
        return np.where(codes < 0, np.nan, codes).astype(np.float64), labels
    return _finite(numeric_values(column, ctx.config.io.thousands)), None


def model_data(ctx: SurveyContext) -> ModelData:
    """The rows and features that every model-based check uses. Computed once per survey."""
    return ctx.cache.get_or_compute(cache_keys.MODEL_MATRIX, lambda: _prepare(ctx))


def _prepare(ctx: SurveyContext) -> ModelData:
    stratify = ctx.task.target if ctx.task.type is TaskType.CLASSIFICATION else None
    frame = ctx.sample(ctx.config.target.max_model_rows, "model", stratify=stratify)
    y, labels = target_values(ctx, frame)
    known = ~np.isnan(y)
    frame, y = frame[known], y[known]
    if labels is not None:
        present = np.unique(y.astype(np.int64))  # the sample can miss a very rare class
        labels = [labels[i] for i in present]
        y = np.searchsorted(present, y).astype(np.float64)
    names = model_features(ctx)
    categorical = np.array([ctx.schema[n].inferred in CATEGORICAL for n in names], dtype=bool)
    columns = [
        encode(frame[n]) if is_category else _finite(numeric_values(frame[n], _thousands(ctx)))
        for n, is_category in zip(names, categorical, strict=True)
    ]
    return ModelData(
        x=np.column_stack(columns) if columns else np.empty((len(frame), 0)),
        names=names,
        categorical=categorical,
        y=y,
        labels=labels,
        groups=_group_codes(ctx, frame),
        rows=frame.index.to_numpy(dtype=np.intp),
        time=_times(ctx, frame),
    )


def encode(column: Column) -> Floats:
    """Category codes with the most common level first. Beyond 254 levels the rest share a code."""
    codes, levels = pd.factorize(hashable(column), sort=False)
    counts = np.bincount(codes[codes >= 0], minlength=len(levels))
    rank = np.empty(len(levels), dtype=np.float64)
    rank[np.argsort(-counts, kind="stable")] = np.arange(len(levels))
    rank = np.minimum(rank, MAX_LEVELS - 1)
    coded: Floats = np.append(rank, np.nan)[codes]  # -1, a missing value, finds the NaN at the end
    return coded


def rank_code(column: Column) -> Floats:
    """An identifier as its place in sorted order, so a model can see whether order matters."""
    values = hashable(column)
    if not pd.api.types.is_numeric_dtype(values.dtype):
        values = values.astype(object).map(str, na_action="ignore")
    ranks = values.rank(method="dense").to_numpy(dtype=np.float64, na_value=np.nan)
    return np.asarray(ranks, dtype=np.float64)


def _group_codes(ctx: SurveyContext, frame: pd.DataFrame) -> Ints | None:
    if not ctx.task.groups:
        return None
    parts = pd.DataFrame({g: pd.factorize(hashable(frame[g]))[0] for g in ctx.task.groups})
    numbers = parts.groupby(list(parts), sort=False).ngroup()
    return np.asarray(numbers, dtype=np.int64)


def _times(ctx: SurveyContext, frame: pd.DataFrame) -> Floats | None:
    if ctx.task.time is None:
        return None
    times = parse_time(frame[ctx.task.time])
    return np.where(times.valid, times.stamp.astype(np.float64), np.nan)


def _thousands(ctx: SurveyContext) -> str | None:
    return ctx.config.io.thousands


def _finite(column: Column) -> Floats:
    values = column.to_numpy(dtype=np.float64, copy=True)
    values[~np.isfinite(values)] = np.nan
    return values
