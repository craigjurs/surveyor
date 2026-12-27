"""Hopkins statistic, gap statistic, silhouette, BIC and stability (SPEC-05 4.1)."""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.special import logsumexp
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.mixture import GaussianMixture

from surveyor.clustering.matrix import ClusterMatrix, Floats
from surveyor.core.linalg import product
from surveyor.coverage.geometry import nearest_distance, neighbours, sobol

MAX_PROBES = 500
PROBE_SHARE = 0.1
HOPKINS_REPEATS = 10
MIN_PROBES = 10
MAX_SOBOL_POWER = 20
SILHOUETTE_ROWS = 5_000
GAP_ROWS = 2_000
MIXTURE_ROWS = 5_000
STABILITY_ROWS = 10_000
SUBSAMPLE = 0.8
N_INIT = 10
REFERENCE_N_INIT = 3


def _state(rng: np.random.Generator) -> int:
    return int(rng.integers(0, 2**31 - 1))


def _take(n: int, most: int, rng: np.random.Generator) -> Any:
    return np.arange(n) if n <= most else np.sort(rng.choice(n, most, replace=False))


def probes_inside(matrix: ClusterMatrix, m: int, rng: np.random.Generator) -> Floats:
    """The first ``m`` points of a scrambled Sobol sequence over the bounding box that lie
    inside the envelope. Fewer when the envelope is a very small part of the box."""
    power = max(4, math.ceil(math.log2(4 * m)))
    seed = rng.integers(0, 2**63 - 1)
    while True:
        # The same sequence, longer: its start is the points of the round before.
        points = matrix.in_box(sobol(matrix.d, power, np.random.default_rng(seed)))
        inside = points[matrix.envelope.contains(points)]
        if len(inside) >= m or power >= MAX_SOBOL_POWER:
            return inside[:m]
        power += 2


def hopkins(matrix: ClusterMatrix, rng: np.random.Generator) -> dict[str, Any] | None:
    """The Hopkins statistic in its power form, over ten draws.

    Each draw compares two sets of distances. From an empty spot inside the envelope to the
    nearest row, and from a row to its nearest other row. In data without groups the two are
    alike and H is near 0.5. In data with groups the empty spots are far from any row, and H
    goes to 1. Returns None when the envelope holds too few spots or rows.
    """
    x, d = matrix.x, matrix.d
    m = min(MAX_PROBES, math.ceil(PROBE_SHARE * len(x)))
    index = neighbours(x)
    # Rows are drawn from inside the envelope, where the empty spots are. A row at the edge of
    # the data has neighbours on one side only, and would count as lonely for no good reason.
    candidates = np.flatnonzero(matrix.envelope.contains(x))
    m = min(m, len(candidates))
    values = []
    for _ in range(HOPKINS_REPEATS):
        spots = probes_inside(matrix, m, rng)
        if len(spots) < MIN_PROBES or m < MIN_PROBES:
            return None
        chosen = rng.choice(candidates, size=len(spots), replace=False)
        u = nearest_distance(index, spots)
        w = index.kneighbors(x[chosen], n_neighbors=2)[0][:, 1]
        with np.errstate(divide="ignore"):
            log_u, log_w = logsumexp(d * np.log(u)), logsumexp(d * np.log(w))
        if not (np.isfinite(log_u) or np.isfinite(log_w)):
            values.append(0.5)
        else:
            values.append(float(1.0 / (1.0 + np.exp(np.clip(log_w - log_u, -700, 700)))))
    return {
        "hopkins": float(np.mean(values)),
        "hopkins_std": float(np.std(values)),
        "n_probes": m,
        "n_repeats": HOPKINS_REPEATS,
    }


def _inertia(x: Floats, k: int, n_init: int, state: int) -> tuple[float, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # fewer distinct points than clusters
        model = KMeans(n_clusters=k, n_init=n_init, random_state=state).fit(x)
    return float(model.inertia_), model.labels_


@dataclass(frozen=True)
class Structure:
    ks: list[int]
    inertia: list[float]
    silhouette: list[float | None]
    gap: list[float]
    gap_se: list[float]
    bic: list[float | None]
    k_gap: int
    k_silhouette: int
    best_silhouette: float
    k_bic: int | None
    n_reference_sets: int

    @property
    def k_star(self) -> int:
        """The number of groups that the stability check tests."""
        return self.k_gap if self.k_gap > 1 else self.k_silhouette

    def table(self) -> list[dict[str, Any]]:
        return [
            {
                "k": k,
                "inertia": self.inertia[i],
                "silhouette": self.silhouette[i],
                "gap": self.gap[i],
                "gap_se": self.gap_se[i],
                "bic": self.bic[i],
            }
            for i, k in enumerate(self.ks)
        ]


def uniform_in_envelope(matrix: ClusterMatrix, n: int, rng: np.random.Generator) -> Floats:
    """``n`` points drawn evenly from inside the envelope, by rejection from the bounding box.
    Fewer when the envelope is a very small part of the box."""
    kept: list[Floats] = []
    found = 0
    for _ in range(64):
        batch = matrix.in_box(rng.random((max(4 * n, 4096), matrix.d)))
        inside = batch[matrix.envelope.contains(batch)]
        kept.append(inside)
        found += len(inside)
        if found >= n:
            break
    return np.concatenate(kept)[:n]


def find_structure(
    matrix: ClusterMatrix, k_max: int, n_reference: int, rng: np.random.Generator
) -> Structure | None:
    """K-means for 1 to ``k_max`` groups, read in three ways (SPEC-05 4.1)."""
    x = matrix.x
    k_max = min(k_max, len(np.unique(x, axis=0)) - 1)
    if k_max < 2:
        return None
    ks = list(range(1, k_max + 1))
    state = _state(rng)
    sample = _take(len(x), SILHOUETTE_ROWS, rng)
    inertia: list[float] = []
    silhouette: list[float | None] = []
    for k in ks:
        within, labels = _inertia(x, k, N_INIT, state)
        inertia.append(within)
        if k == 1 or len(np.unique(labels[sample])) < 2:
            silhouette.append(None)
        else:
            silhouette.append(float(silhouette_score(x[sample], labels[sample])))
    scored = [(s, k) for s, k in zip(silhouette, ks, strict=True) if s is not None]
    if not scored:
        return None
    best_silhouette, k_silhouette = max(scored, key=lambda pair: (pair[0], -pair[1]))

    gap, gap_se = _gap(matrix, ks, n_reference, rng, state)
    k_gap = ks[-1]
    for i in range(len(ks) - 1):
        if gap[i] >= gap[i + 1] - gap_se[i + 1]:
            k_gap = ks[i]
            break

    part = x[_take(len(x), MIXTURE_ROWS, rng)]
    bic: list[float | None] = []
    for k in ks:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                mixture = GaussianMixture(
                    k, covariance_type="full", n_init=2, random_state=state
                ).fit(part)
            bic.append(float(mixture.bic(part)))
        except (ValueError, np.linalg.LinAlgError):  # a group too thin for a full covariance
            bic.append(None)
    known = [(b, k) for b, k in zip(bic, ks, strict=True) if b is not None]
    return Structure(
        ks=ks,
        inertia=inertia,
        silhouette=silhouette,
        gap=gap,
        gap_se=gap_se,
        bic=bic,
        k_gap=k_gap,
        k_silhouette=k_silhouette,
        best_silhouette=best_silhouette,
        k_bic=min(known)[1] if known else None,
        n_reference_sets=n_reference,
    )


def _gap(
    matrix: ClusterMatrix, ks: list[int], n_reference: int, rng: np.random.Generator, state: int
) -> tuple[list[float], list[float]]:
    """Tibshirani, Walther and Hastie (2001): how much tighter k groups are in the data than
    in points spread evenly over the region the data covers."""
    data = matrix.x[_take(matrix.n, GAP_ROWS, rng)]
    references = [uniform_in_envelope(matrix, len(data), rng) for _ in range(n_reference)]
    references = [r for r in references if len(r) > max(ks)]
    gap, gap_se = [], []
    for k in ks:
        if len(data) <= k or not references:
            gap.append(0.0)
            gap_se.append(0.0)
            continue
        log_w = math.log(max(_inertia(data, k, N_INIT, state)[0], 1e-300))
        logs = np.array(
            [
                math.log(max(_inertia(r, k, REFERENCE_N_INIT, state + 1 + b)[0], 1e-300))
                for b, r in enumerate(references)
            ]
        )
        gap.append(float(logs.mean() - log_w))
        gap_se.append(float(logs.std() * math.sqrt(1.0 + 1.0 / len(references))))
    return gap, gap_se


def stability(
    matrix: ClusterMatrix, k: int, pairs: int, rng: np.random.Generator
) -> dict[str, Any]:
    """The same grouping from two different parts of the data: the adjusted Rand index on the
    rows that both parts hold, over ``pairs`` pairs of 80% subsamples."""
    x = matrix.x[_take(matrix.n, STABILITY_ROWS, rng)]
    n = len(x)
    size = max(k + 1, round(SUBSAMPLE * n))
    values = []
    for _ in range(pairs):
        a = rng.choice(n, size, replace=False)
        b = rng.choice(n, size, replace=False)
        labels_a = np.full(n, -1)
        labels_b = np.full(n, -1)
        labels_a[a] = _inertia(x[a], k, N_INIT, _state(rng))[1]
        labels_b[b] = _inertia(x[b], k, N_INIT, _state(rng))[1]
        both = (labels_a >= 0) & (labels_b >= 0)
        values.append(float(adjusted_rand_score(labels_a[both], labels_b[both])))
    return {
        "mean_ari": float(np.mean(values)),
        "ari_std": float(np.std(values)),
        "min_ari": float(np.min(values)),
        "k": k,
        "n_pairs": pairs,
        "n_rows_clustered": n,
    }


MAP_CELLS = (36, 24)
MAP_ROWS = 20_000


def group_map(
    matrix: ClusterMatrix, k: int, min_count: int, rng: np.random.Generator
) -> dict[str, Any] | None:
    """The ``k`` groups of k-means, seen on the two directions that spread the rows most.

    No row is drawn. The plane is cut into cells, a cell is shown when it holds at least
    ``min_count`` rows, with the colour of the group that most of them belong to and a size that
    grows with their number. Groups are numbered from the largest. None when the matrix has one
    dimension or the groups cannot be formed."""
    if matrix.d < 2 or k < 2 or matrix.n <= k:
        return None
    x = matrix.x[_take(matrix.n, MAP_ROWS, rng)]
    labels = np.asarray(_inertia(x, k, N_INIT, _state(rng))[1])
    sizes = np.bincount(labels, minlength=k)
    if (sizes == 0).any():
        return None
    order = np.argsort(-sizes, kind="stable")
    number = np.empty(k, dtype=np.intp)
    number[order] = np.arange(1, k + 1)
    centred = x - x.mean(axis=0)
    _, singular, directions = np.linalg.svd(centred, full_matrices=False)
    flat = product(centred, directions[:2].T)
    total = float((singular**2).sum())
    lo, hi = flat.min(axis=0), flat.max(axis=0)
    span = np.where(hi > lo, hi - lo, 1.0)
    cells = np.asarray(MAP_CELLS)
    place = np.minimum(((flat - lo) / span * cells).astype(np.intp), cells - 1)
    key = place[:, 0] * cells[1] + place[:, 1]
    counts = np.zeros((cells[0] * cells[1], k), dtype=np.intp)
    np.add.at(counts, (key, labels), 1)
    in_cell = counts.sum(axis=1)
    shown = np.flatnonzero(in_cell >= min_count)
    if not len(shown):
        return None
    winner = counts[shown].argmax(axis=1)
    centre_x = lo[0] + (shown // cells[1] + 0.5) / cells[0] * span[0]
    centre_y = lo[1] + (shown % cells[1] + 0.5) / cells[1] * span[1]
    largest = float(in_cell[shown].max())
    series, notes, groups = [], [], []
    for g in order:
        mine = winner == g
        series.append(
            {
                "name": f"Group {number[g]}",
                "x": [float(v) for v in centre_x[mine]],
                "y": [float(v) for v in centre_y[mine]],
                "size": [float(8 + 70 * math.sqrt(c / largest)) for c in in_cell[shown][mine]],
            }
        )
        middle = flat[labels == g].mean(axis=0)
        notes.append({"x": float(middle[0]), "y": float(middle[1]), "text": str(number[g])})
        groups.append({"group": int(number[g]), "share_of_rows": float(sizes[g] / len(x))})
    return {
        "series": series,
        "annotations": notes,
        "groups": groups,
        "variance_shown": float((singular[:2] ** 2).sum() / total) if total > 0 else 0.0,
        "share_of_rows_drawn": float(in_cell[shown].sum() / len(x)),
        "k": k,
    }
