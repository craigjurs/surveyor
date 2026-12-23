"""Probes, the support envelope and the distance ruler (SPEC-03 4.2-4.4).

The functions here take plain arrays in the unit cube, so the same code serves the whole data,
one pair of columns and one group of rows.
"""

from __future__ import annotations

import inspect
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from scipy.stats import qmc
from sklearn.cluster import DBSCAN
from sklearn.neighbors import NearestNeighbors

from surveyor.core.linalg import product

if TYPE_CHECKING:
    Floats = npt.NDArray[np.float64]
    Ints = npt.NDArray[np.intp]
    Flags = npt.NDArray[np.bool_]

MIN_PROBE_POWER = 10
MAX_PROBE_POWER = 15
MIN_INSIDE = 256
QUANTILE_OF_SPACING = 0.95
REGION_EPS = 1.5
"""Hole probes closer than this many ``tau`` belong to one region."""
MIN_REGION_PROBES = 3
MAX_REGIONS = 10
_SOBOL_TAKES_RNG = "rng" in inspect.signature(qmc.Sobol.__init__).parameters


def sobol(d: int, m: int, rng: np.random.Generator) -> Floats:
    """``2**m`` scrambled Sobol points in the unit cube (R-03.2)."""
    seed: dict[str, Any] = {"rng": rng} if _SOBOL_TAKES_RNG else {"seed": rng}
    points: Floats = qmc.Sobol(d, scramble=True, **seed).random_base2(m)
    return points


def probe_power(n: int) -> int:
    """``m`` with ``2**m`` probes for ``n`` rows: four probes a row, between 1,024 and 32,768."""
    return min(MAX_PROBE_POWER, max(MIN_PROBE_POWER, math.ceil(math.log2(4 * max(n, 1)))))


def neighbours(points: Floats) -> NearestNeighbors:
    return NearestNeighbors(algorithm="kd_tree", metric="euclidean").fit(points)


def nearest_distance(index: NearestNeighbors, points: Floats) -> Floats:
    """Distance from each point to the nearest indexed point."""
    if len(points) == 0:
        return np.empty(0, dtype=np.float64)
    distance: Floats = index.kneighbors(points, n_neighbors=1)[0][:, 0]
    return distance


def spacing(points: Floats) -> Floats:
    """``d_nn``: from each distinct point, the distance to the nearest other one."""
    distinct = np.unique(points, axis=0)
    if len(distinct) < 2:
        return np.zeros(len(distinct), dtype=np.float64)
    distance: Floats = neighbours(distinct).kneighbors(distinct, n_neighbors=2)[0][:, 1]
    return distance


def grid_step(points: Floats) -> float:
    """The largest usual step between neighbouring values of one column: the median gap between
    its distinct values. Close to 0 for a measured column, 1/51 for whole numbers from 1 to 52."""
    steps = [0.0]
    for j in range(points.shape[1]):
        values = np.unique(points[:, j])
        if len(values) > 1:
            steps.append(float(np.median(np.diff(values))))
    return max(steps)


def ruler(points: Floats, hole_factor: float, grid_floor: bool = False) -> float:
    """``tau``: how far from every data point counts as too far (SPEC-03 4.2)."""
    d_nn = spacing(points)
    tau = float(hole_factor * np.quantile(d_nn, QUANTILE_OF_SPACING)) if len(d_nn) else 0.0
    return max(tau, grid_step(points)) if grid_floor else tau


@dataclass(frozen=True)
class Envelope:
    """The data's support as an intersection of slabs, one for each direction (SPEC-03 4.3)."""

    directions: Floats
    lo: Floats
    hi: Floats

    @classmethod
    def fit(
        cls, points: Floats, n_directions: int, quantile: float, rng: np.random.Generator
    ) -> Envelope:
        d = points.shape[1]
        extra = rng.standard_normal((max(n_directions - d, 0), d))
        extra /= np.linalg.norm(extra, axis=1, keepdims=True)
        directions = np.vstack([np.eye(d), extra])[: max(n_directions, d)]
        lo, hi = np.quantile(product(points, directions.T), [quantile, 1.0 - quantile], axis=0)
        return cls(directions=directions, lo=np.asarray(lo), hi=np.asarray(hi))

    def contains(self, points: Floats) -> Flags:
        inside = np.ones(len(points), dtype=bool)
        for start in range(0, len(points), 8192):  # bounded memory for many probes
            projected = product(points[start : start + 8192], self.directions.T)
            inside[start : start + 8192] = ((projected >= self.lo) & (projected <= self.hi)).all(
                axis=1
            )
        return inside


@dataclass(frozen=True)
class Probes:
    points: Floats
    """Every probe, inside the envelope or not."""
    inside: Flags
    enough: bool
    """False when fewer than 256 probes fell inside, even after doubling the number once."""

    @property
    def inside_points(self) -> Floats:
        return self.points[self.inside]

    @property
    def n_inside(self) -> int:
        return int(self.inside.sum())


def make_probes(
    envelope: Envelope, d: int, n: int, rng: np.random.Generator, power: int | None = None
) -> Probes:
    """Sobol probes and which of them lie inside the envelope (SPEC-03 4.4)."""
    m = probe_power(n) if power is None else power
    engine_seed = rng.integers(0, 2**63 - 1)
    points = sobol(d, m, np.random.default_rng(engine_seed))
    inside = envelope.contains(points)
    if inside.sum() < MIN_INSIDE and power is None:
        # The same sequence, twice as long: its first half is the points above.
        points = sobol(d, m + 1, np.random.default_rng(engine_seed))
        inside = envelope.contains(points)
    return Probes(points=points, inside=inside, enough=bool(inside.sum() >= MIN_INSIDE))


@dataclass(frozen=True)
class Region:
    """A group of probes that lie together."""

    probes: Ints
    """Positions among the probes that were clustered."""


def regions(points: Floats, eps: float, min_samples: int = MIN_REGION_PROBES) -> list[Region]:
    """Groups of points within ``eps`` of each other, largest first. Loose points are left out."""
    if len(points) < min_samples or eps <= 0:
        return []
    labels = DBSCAN(eps=eps, min_samples=min_samples).fit(points).labels_
    found = [np.flatnonzero(labels == label) for label in np.unique(labels) if label >= 0]
    found.sort(key=lambda members: (-len(members), int(members[0])))
    return [Region(probes=members.astype(np.intp)) for members in found]


@dataclass(frozen=True)
class HoleAnalysis:
    """Where, inside the support of some points, there are no points (SPEC-03 4.5.1)."""

    tau: float
    envelope: Envelope
    probes: Probes
    hole: Flags
    """One flag for each inside probe."""
    regions: list[Region]
    """Groups of hole probes, as positions among the hole probes."""

    @property
    def n_inside(self) -> int:
        return self.probes.n_inside

    @property
    def hole_fraction(self) -> float:
        return float(self.hole.mean()) if len(self.hole) else 0.0

    @property
    def hole_points(self) -> Floats:
        return self.probes.inside_points[self.hole]


def find_holes(
    points: Floats,
    *,
    hole_factor: float,
    n_directions: int,
    quantile: float,
    rng: np.random.Generator,
    power: int | None = None,
    grid_floor: bool = False,
    min_region_eps: float = 0.0,
) -> HoleAnalysis:
    """Envelope, probes, ruler and hole regions of one set of points in the unit cube."""
    envelope = Envelope.fit(points, n_directions, quantile, rng)
    probes = make_probes(envelope, points.shape[1], len(points), rng, power)
    tau = ruler(points, hole_factor, grid_floor)
    distance = nearest_distance(neighbours(points), probes.inside_points)
    hole = distance > tau
    return HoleAnalysis(
        tau=tau,
        envelope=envelope,
        probes=probes,
        hole=hole,
        regions=regions(probes.inside_points[hole], max(REGION_EPS * tau, min_region_eps)),
    )


UNIFORM_BATCH = 65_536
UNIFORM_MAX_BATCHES = 64


def uniform_inside(envelope: Envelope, d: int, n: int, rng: np.random.Generator) -> Floats:
    """Up to ``n`` points drawn evenly from inside the envelope, by rejection from the cube.

    Returns fewer when the envelope is so small a part of the cube that about four million draws
    don't yield ``n`` points.
    """
    kept: list[Floats] = []
    found = 0
    for _ in range(UNIFORM_MAX_BATCHES):
        batch = rng.random((UNIFORM_BATCH, d))
        inside = batch[envelope.contains(batch)]
        kept.append(inside)
        found += len(inside)
        if found >= n:
            break
    return np.concatenate(kept)[:n]


def gini(counts: Floats) -> float:
    """Gini coefficient of counts: 0 when all are equal, near 1 when one holds everything."""
    values = np.sort(np.asarray(counts, dtype=np.float64))
    total = values.sum()
    if len(values) == 0 or total <= 0:
        return 0.0
    ranks = np.arange(1, len(values) + 1)
    return float(
        (2.0 * (ranks * values).sum() / (len(values) * total)) - (len(values) + 1) / len(values)
    )


def top_share(counts: Floats, share: float = 0.05) -> float:
    """The share of all rows that sit in the fullest ``share`` of the cells."""
    total = counts.sum()
    if len(counts) == 0 or total <= 0:
        return 0.0
    k = max(1, math.ceil(share * len(counts)))
    return float(np.sort(counts)[-k:].sum() / total)


def cell_counts(cells: Floats, points: Floats) -> tuple[Floats, Ints]:
    """Rows per cell, and each point's cell, with every point in the cell of its nearest probe."""
    if len(cells) == 0:
        return np.zeros(0, dtype=np.float64), np.zeros(len(points), dtype=np.intp)
    nearest = neighbours(cells).kneighbors(points, n_neighbors=1)[1][:, 0].astype(np.intp)
    return np.bincount(nearest, minlength=len(cells)).astype(np.float64), nearest
