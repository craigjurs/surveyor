"""Mutual information between features and the target, and between features (SPEC-04 4.3).

Mutual information says how much knowing one column reduces the uncertainty about another. It
is 0 when the two have nothing to do with each other, and it sees relations of any shape, not
just straight lines. The unit here is the nat.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.schema import ColumnType
from surveyor.core.task import TaskType
from surveyor.information import knn_mi
from surveyor.information.famd import CATEGORICAL, feature_columns
from surveyor.models.cv import run_together
from surveyor.models.prep import encode, target_values
from surveyor.profile import numeric_values

Floats = npt.NDArray[np.float64]
Bools = npt.NDArray[np.bool_]

N_NEIGHBORS = 3
DISCRETE_LEVELS = 20
"""A whole-number column with at most this many values is treated as discrete."""
TOP = 20
"""Features that get an interval, and that the report lists."""
QUANTILE = 95.0


def shuffle_threshold(shuffled: Floats, axis: int = 0) -> Floats:
    """The 95th percentile of what shuffles gave: the smallest of their values that has 95% of
    them at or below it. With 20 shuffles that is the largest, so that data without any relation
    passes in 1 case of 21. A percentile that interpolates lies just above the second largest,
    and lets such data pass in about 2 cases of 21."""
    found: Floats = np.percentile(shuffled, QUANTILE, axis=axis, method="higher")
    return found


BATCH = 4
"""Shuffles of the target that run before features that can't pass any more are dropped. A fixed
number, so that the result is the same on every machine."""
MIN_ROWS = 50
SUPERVISED = (TaskType.CLASSIFICATION, TaskType.REGRESSION)


def linfoot(mi: Any) -> Any:
    """The information coefficient of Linfoot (1957): ``sqrt(1 - exp(-2 I))``, from 0 to 1.

    For two columns that are jointly normal it equals the absolute correlation.
    """
    return np.sqrt(1.0 - np.exp(-2.0 * np.maximum(mi, 0.0)))


def entropy(codes: npt.NDArray[Any]) -> float:
    """Entropy of a discrete column in nats, from the shares of its values."""
    _, counts = np.unique(codes, return_counts=True)
    p = counts / counts.sum()
    return float(-(p * np.log(p)).sum())


@dataclass(frozen=True)
class Features:
    """The feature columns as numbers, ready for a mutual information estimate."""

    x: Floats
    names: list[str]
    discrete: Bools
    rows: npt.NDArray[np.intp]
    """Positions of the rows of ``x`` in the frame they were taken from."""


def encode_features(ctx: SurveyContext, frame: pd.DataFrame) -> Features:
    """Numeric features with the median for a missing value, and category features as codes
    with a code of their own for a missing value. Columns with more than 50 levels stay out."""
    numeric, categorical, _ = feature_columns(ctx)
    names = [name for name in ctx.feature_columns() if name in numeric or name in categorical]
    columns, discrete = [], []
    for name in names:
        kind = ctx.schema[name]
        if kind.inferred in CATEGORICAL:
            codes = encode(frame[name])
            values = np.where(np.isnan(codes), np.nanmax(codes, initial=-1.0) + 1.0, codes)
            discrete.append(True)
        else:
            values = numeric_values(frame[name], ctx.config.io.thousands).to_numpy(
                dtype=np.float64, copy=True
            )
            values[~np.isfinite(values)] = np.nan
            if np.isnan(values).all():
                values[:] = 0.0
            values[np.isnan(values)] = np.nanmedian(values)
            discrete.append(
                kind.inferred is ColumnType.NUMERIC_DISCRETE and kind.n_unique <= DISCRETE_LEVELS
            )
        columns.append(values)
    x = np.column_stack(columns) if columns else np.empty((len(frame), 0))
    return Features(x, names, np.array(discrete, dtype=bool), np.arange(len(frame), dtype=np.intp))


@dataclass(frozen=True)
class Relevance:
    features: Features
    y: Floats
    classification: bool
    target_entropy: float | None
    """H(Y) in nats from the class shares. None for regression."""
    mi: Floats
    relevant: Bools
    """Whether the estimate is above the 95th percentile of what shuffled targets give."""
    threshold: Floats
    """That percentile. NaN for a feature that was dropped early because it could not pass."""
    intervals: dict[int, tuple[float, float]]
    """Feature position -> 90% interval of its estimate, for the top features."""
    resample: str


def estimate(
    x: Floats,
    discrete: Bools,
    y: Floats,
    classification: bool,
    seed: int,
    columns: npt.NDArray[np.intp] | None = None,
) -> Floats:
    """Mutual information of each column of ``x`` with ``y``, by the nearest-neighbour estimators
    of Kraskov et al. (2004) and Ross (2014) with 3 neighbours (``knn_mi``). ``classification``
    says that ``y`` is discrete. ``columns`` are the places of the columns among all features."""
    return knn_mi.estimate(x, discrete, y, classification, seed, N_NEIGHBORS, columns)


def estimate_together(
    x: Floats, discrete: Bools, y: Floats, classification: bool, seed: int
) -> Floats:
    """``estimate`` with the columns shared out over the processors. A column's result doesn't
    depend on how they are shared out."""
    places = np.arange(x.shape[1], dtype=np.intp)
    parts = [part for part in np.array_split(places, os.cpu_count() or 1) if len(part)]
    found = run_together(
        [
            lambda part=part: estimate(x[:, part], discrete[part], y, classification, seed, part)
            for part in parts
        ]
    )
    return np.concatenate(found) if found else np.zeros(0)


def relevance(ctx: SurveyContext) -> Relevance | None:
    """Mutual information of every feature with the target. Computed once per survey."""
    return ctx.cache.get_or_compute(cache_keys.MI_RELEVANCE, lambda: _relevance(ctx))


def _relevance(ctx: SurveyContext) -> Relevance | None:
    if ctx.task.type not in SUPERVISED or ctx.task.target is None:
        return None
    config = ctx.config.information
    classification = ctx.task.type is TaskType.CLASSIFICATION
    frame = ctx.sample(config.mi_rows, "mi", stratify=ctx.task.target if classification else None)
    y, _ = target_values(ctx, frame)
    known = ~np.isnan(y)
    features = encode_features(ctx, frame)
    x, y = features.x[known], y[known]
    features = Features(x, features.names, features.discrete, np.flatnonzero(known))
    if len(y) < MIN_ROWS or x.shape[1] == 0 or len(np.unique(y)) < 2:
        return None

    rng = ctx.rng_for("information:relevance")
    discrete = features.discrete
    mi = estimate_together(x, discrete, y, classification, _seed(rng))

    # The threshold is the value at this place of the sorted shuffles (``shuffle_threshold``).
    # A feature with this many shuffles at or above its own estimate cannot pass.
    reps = config.mi_permutations
    place = math.ceil(QUANTILE / 100 * (reps - 1))
    enough = reps - place
    shuffled = np.full((reps, x.shape[1]), np.nan)
    active = np.flatnonzero(mi > 0)
    orders = [rng.permutation(len(y)) for _ in range(reps)]
    seeds = [_seed(rng) for _ in range(reps)]
    for start in range(0, reps, BATCH):
        if not len(active):
            break
        batch = range(start, min(start + BATCH, reps))
        columns = active
        halves = [part for part in np.array_split(columns, 2) if len(part)]
        found = run_together(
            [
                lambda b=b, c=c: estimate(
                    x[:, c], discrete[c], y[orders[b]], classification, seeds[b], c
                )
                for b in batch
                for c in halves
            ]
        )
        for i, b in enumerate(batch):
            shuffled[b, columns] = np.concatenate(found[i * len(halves) : (i + 1) * len(halves)])
        above = (shuffled[: batch[-1] + 1, active] >= mi[active]).sum(axis=0)
        active = active[above < enough]

    threshold = np.full(x.shape[1], np.nan)
    relevant = np.zeros(x.shape[1], dtype=bool)
    for j in active:  # these have all their shuffles
        threshold[j] = shuffle_threshold(shuffled[:, j])
        relevant[j] = mi[j] > threshold[j]

    top = np.argsort(-mi, kind="stable")[:TOP]
    intervals = _intervals(
        x[:, top], discrete[top], y, classification, mi[top], top, config.resample, rng,
        config.mi_bootstrap,
    )  # fmt: skip
    return Relevance(
        features=features,
        y=y,
        classification=classification,
        target_entropy=entropy(y) if classification else None,
        mi=mi,
        relevant=relevant,
        threshold=threshold,
        intervals={int(j): interval for j, interval in zip(top, intervals, strict=True)},
        resample=config.resample,
    )


def _intervals(
    x: Floats,
    discrete: Bools,
    y: Floats,
    classification: bool,
    mi: Floats,
    places: npt.NDArray[np.intp],
    resample: str,
    rng: np.random.Generator,
    reps: int,
) -> list[tuple[float, float]]:
    """A 90% interval for each estimate.

    ``half`` estimates on a random half of the rows, each row at most once. The spread of such
    estimates is close to the spread of the estimate on all rows, and it is centred on that
    estimate here. ``bootstrap`` draws rows with repeats: a repeated row is its own nearest
    neighbour, which the estimator reads as a strong relation (proposal 0030).
    """
    n = len(y)
    if resample == "half":
        draws = [np.sort(rng.choice(n, size=n // 2, replace=False)) for _ in range(reps)]
    else:
        draws = [np.sort(rng.integers(0, n, size=n)) for _ in range(reps)]
    seeds = [_seed(rng) for _ in range(reps)]
    found = np.array(
        run_together(
            [
                lambda rows=rows, seed=seed: estimate(
                    x[rows], discrete, y[rows], classification, seed, places
                )
                for rows, seed in zip(draws, seeds, strict=True)
            ]
        )
    )
    low, high = np.percentile(found, [5.0, 95.0], axis=0)
    if resample == "half":
        centre = found.mean(axis=0)
        low, high = mi + (low - centre), mi + (high - centre)
    return [(max(0.0, float(a)), max(0.0, float(b))) for a, b in zip(low, high, strict=True)]


def _seed(rng: np.random.Generator) -> int:
    return int(rng.integers(0, 2**31 - 1))


def discrete_mi(a: npt.NDArray[Any], b: npt.NDArray[Any]) -> float:
    """Mutual information of two discrete columns from their table of counts, in nats, with the
    Miller-Madow correction for the bias of small counts."""
    _, a_codes = np.unique(a, return_inverse=True)
    _, b_codes = np.unique(b, return_inverse=True)
    n = len(a_codes)
    table = np.zeros((a_codes.max() + 1, b_codes.max() + 1))
    np.add.at(table, (a_codes, b_codes), 1.0)
    joint = table / n
    pa, pb = joint.sum(axis=1), joint.sum(axis=0)
    filled = joint > 0
    plug_in = float((joint[filled] * np.log(joint[filled] / np.outer(pa, pb)[filled])).sum())
    # Miller-Madow: each entropy gains (cells in use - 1) / 2n, and I = H(a) + H(b) - H(a, b).
    correction = ((pa > 0).sum() + (pb > 0).sum() - filled.sum() - 1) / (2 * n)
    return max(0.0, plug_in + float(correction))
