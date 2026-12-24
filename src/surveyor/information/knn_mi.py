"""Mutual information from nearest neighbours (ADR-0022).

These are the estimators that ``sklearn.feature_selection.mutual_info_classif`` and
``mutual_info_regression`` use: Kraskov, Stögbauer and Grassberger (2004) for two continuous
columns, and Ross (2014) for a continuous with a discrete column. The work on one column is done
with sorted arrays where scikit-learn builds a tree, which is two to three times faster, and a
column's result doesn't depend on which other columns are estimated in the same call.

The numbers equal those of scikit-learn's formulas exactly, with two differences that ADR-0022
measures. The noise that breaks ties comes from another random stream, so columns with many
equal values differ as much as two seeds of scikit-learn do. And for a class of fewer than 8
rows scikit-learn takes distances by a formula that rounds, where these are exact.

All results are in nats and never below 0.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
from scipy.spatial import cKDTree
from scipy.special import digamma

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.intp]

NOISE = 1e-10
"""Size of the noise that breaks ties between equal values, as in scikit-learn."""

TARGET_PLACE = 2**31 - 1
"""The place that stands for the target in the seed of its noise."""


def kth_distance_sorted(v: Floats, k: int) -> Floats:
    """For each value of a sorted array, the distance to its ``k``-th nearest other value.

    The ``k`` nearest values of ``v[i]`` and ``v[i]`` itself fill one window of ``k + 1``
    neighbours in the sorted array. The distance is the smallest reach over the windows.
    """
    n = len(v)
    padded = np.concatenate([np.full(k, -np.inf), v, np.full(k, np.inf)])
    best = np.full(n, np.inf)
    for right in range(k + 1):
        reach = np.maximum(v - padded[right : right + n], padded[right + k : right + k + n] - v)
        best = np.minimum(best, reach)
    return best


def count_within(sorted_values: Floats, points: Floats, radius: Floats) -> Ints:
    """How many of ``sorted_values`` lie within ``radius`` of each point: ``|s - p| <= radius``.

    A binary search for ``p - radius`` and ``p + radius`` finds the range, up to the rounding
    of that sum. The ends are then corrected with the difference itself, which is what a tree
    compares, so that the count is exact.
    """
    s = sorted_values
    n = len(s)
    low = np.searchsorted(s, points - radius, side="left")
    high = np.searchsorted(s, points + radius, side="right")
    for _ in range(64):
        changed = False
        out = (low > 0) & (points - s[np.maximum(low - 1, 0)] <= radius)
        if out.any():
            low[out] = np.searchsorted(s, s[low[out] - 1], side="left")
            changed = True
        inside = (low < high) & (points - s[np.minimum(low, n - 1)] > radius)
        if inside.any():
            low[inside] = np.searchsorted(s, s[low[inside]], side="right")
            changed = True
        out = (high < n) & (s[np.minimum(high, n - 1)] - points <= radius)
        if out.any():
            high[out] = np.searchsorted(s, s[high[out]], side="right")
            changed = True
        inside = (high > low) & (s[np.maximum(high - 1, 0)] - points > radius)
        if inside.any():
            high[inside] = np.searchsorted(s, s[high[inside] - 1], side="left")
            changed = True
        if not changed:
            break
    counts: Ints = (high - low).astype(np.intp)
    return counts


def mi_continuous(x: Floats, y: Floats, k: int = 3) -> float:
    """Mutual information of two continuous columns (Kraskov et al. 2004, the first estimator)."""
    n = len(x)
    if n <= k:
        return 0.0
    both = np.column_stack([x, y])
    radius = cKDTree(both).query(both, k=[k + 1], p=np.inf)[0][:, 0]
    radius = np.nextafter(radius, 0)
    nx = count_within(np.sort(x), x, radius)
    ny = count_within(np.sort(y), y, radius)
    mi = digamma(n) + digamma(k) - np.mean(digamma(nx)) - np.mean(digamma(ny))
    return max(0.0, float(mi))


def mi_mixed(c: Floats, d: npt.NDArray[Any], k: int = 3) -> float:
    """Mutual information of a continuous column ``c`` with a discrete column ``d`` (Ross 2014).

    For each row: the distance to its ``k``-th nearest row with the same value of ``d``, and how
    many rows of any value lie within that distance. Rows whose value of ``d`` occurs once are
    left out.
    """
    n = len(c)
    radius = np.zeros(n)
    neighbours = np.zeros(n)
    members = np.zeros(n)
    used = np.ones(n, dtype=bool)
    order = np.argsort(d, kind="stable")
    _, starts, counts = np.unique(d[order], return_index=True, return_counts=True)
    for start, size in zip(starts, counts, strict=True):
        rows = order[start : start + size]
        if size > 1:
            kq = min(k, int(size) - 1)
            by_value = np.argsort(c[rows], kind="stable")
            distance = kth_distance_sorted(c[rows][by_value], kq)
            radius[rows[by_value]] = np.nextafter(distance, 0)
            neighbours[rows] = kq
        else:
            used[rows] = False
        members[rows] = size
    n_used = int(used.sum())
    if n_used == 0:
        return 0.0
    kept = c[used]
    within = count_within(np.sort(kept), kept, radius[used])
    mi = (
        digamma(n_used)
        + np.mean(digamma(neighbours[used]))
        - np.mean(digamma(members[used]))
        - np.mean(digamma(within))
    )
    return max(0.0, float(mi))


def mi_discrete(a: npt.NDArray[Any], b: npt.NDArray[Any]) -> float:
    """Mutual information of two discrete columns from their table of counts, with no
    correction, as scikit-learn computes it for such a pair."""
    _, a_codes = np.unique(a, return_inverse=True)
    _, b_codes = np.unique(b, return_inverse=True)
    table = np.zeros((int(a_codes.max()) + 1, int(b_codes.max()) + 1))
    np.add.at(table, (a_codes, b_codes), 1.0)
    joint = table / len(a_codes)
    outer = np.outer(joint.sum(axis=1), joint.sum(axis=0))
    filled = joint > 0
    return max(0.0, float((joint[filled] * np.log(joint[filled] / outer[filled])).sum()))


def prepared(values: Floats, seed: int, column: int) -> Floats:
    """A continuous column on the scale of its standard deviation, with noise far below any
    real difference so that equal values get an order. The noise depends on the seed and on the
    place of the column only."""
    spread = values.std()
    scaled = values / spread if spread > 0 else values.astype(np.float64)
    rng = np.random.default_rng([seed, column])
    size = max(1.0, float(np.abs(scaled).mean()))
    out: Floats = scaled + NOISE * size * rng.standard_normal(len(scaled))
    return out


def estimate(
    x: Floats,
    discrete: npt.NDArray[np.bool_],
    y: npt.NDArray[Any],
    y_discrete: bool,
    seed: int,
    k: int = 3,
    columns: npt.NDArray[np.intp] | None = None,
) -> Floats:
    """Mutual information of each column of ``x`` with ``y``.

    ``columns`` gives the place of each column of ``x`` in the full set of features, for the
    noise. Without it the places are 0, 1, 2, ...
    """
    places = np.arange(x.shape[1]) if columns is None else columns
    target = y if y_discrete else prepared(np.asarray(y, dtype=np.float64), seed, TARGET_PLACE)
    out = np.zeros(x.shape[1])
    for j in range(x.shape[1]):
        if discrete[j] and y_discrete:
            out[j] = mi_discrete(x[:, j], target)
        elif discrete[j]:
            out[j] = mi_mixed(target, x[:, j], k)
        elif y_discrete:
            out[j] = mi_mixed(prepared(x[:, j], seed, int(places[j])), target, k)
        else:
            out[j] = mi_continuous(prepared(x[:, j], seed, int(places[j])), target, k)
    return out
