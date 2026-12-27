"""The points that the clustering checks look at (SPEC-05 R-05.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
from sklearn.utils.extmath import randomized_svd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import blas_is_sound, product
from surveyor.core.schema import ColumnType
from surveyor.coverage.geometry import Envelope
from surveyor.coverage.space import build_space
from surveyor.information.famd import Famd, build_matrix

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.intp]

CATEGORICAL = (ColumnType.CATEGORICAL, ColumnType.BOOLEAN)
MIN_ROWS = 50
OVERSAMPLE = 10
POWER_ITERATIONS = 4


@dataclass(frozen=True)
class ClusterMatrix:
    x: Floats
    """Rows by dimensions. Distances between rows are plain Euclidean distances."""
    rows: Ints
    """Positions of the rows in ``ctx.data``."""
    source: str
    """``coverage_space`` for a table of numbers. With categories, the distance that was asked
    for: ``famd``, ``kprototypes`` or ``gower``."""
    envelope: Envelope
    """The support of the points, as in SPEC-03 4.3."""
    lo: Floats
    hi: Floats
    """The bounding box of the points."""
    note: dict[str, Any]
    """How the matrix was built, for the evidence of every check that reads it."""

    @property
    def n(self) -> int:
        return int(self.x.shape[0])

    @property
    def d(self) -> int:
        return int(self.x.shape[1])

    def in_box(self, unit: Floats) -> Floats:
        """Points of the unit cube as points of the bounding box."""
        out: Floats = self.lo + unit * (self.hi - self.lo)
        return out

    def evidence(self) -> dict[str, Any]:
        return {"n_rows_used": self.n, "n_dims": self.d, "matrix": self.source, **self.note}


def build(ctx: SurveyContext) -> ClusterMatrix | None:
    """The matrix of this survey, or None when there is nothing to cluster."""
    return ctx.cache.get_or_compute(cache_keys.CLUSTER_MATRIX, lambda: _build(ctx))


def _build(ctx: SurveyContext) -> ClusterMatrix | None:
    features = ctx.feature_columns()
    mixed = any(ctx.schema[name].inferred in CATEGORICAL for name in features)
    x: Floats | None = None
    rows: Ints | None = None
    note: dict[str, Any] = {}
    source = "coverage_space"
    if not mixed:
        space = build_space(ctx)
        if space is not None:
            x, rows = space.u, np.asarray(space.rows, dtype=np.intp)
            note = {"columns": list(space.columns), "pca_used": space.pca_used}
            if space.pca_used:
                note["variance_kept"] = float(space.explained_variance)
    if x is None:
        famd = build_matrix(ctx)
        if famd is None:
            return None
        # The setting is for tables with categories. When none of them can be used (too many
        # values, or one value only), the numbers are measured the usual way.
        method = ctx.config.clustering.mixed_distance if famd.categorical else "famd"
        seed = int(ctx.rng_for("clustering:matrix").integers(0, 2**31 - 1))
        rows = np.asarray(famd.rows, dtype=np.intp)
        rare = rare_value_columns(famd)
        if method == "famd":
            k = min(
                famd.k90 or len(famd.singular), ctx.config.coverage.max_dims, len(famd.singular)
            )
            if k < 1:
                return None
            x, kept = scores(famd, k, seed), float(famd.ratios[:k].sum())
        else:
            if method == "gower":
                take = ctx.config.clustering.gower_max_rows
                if famd.n > take:
                    chosen = np.sort(ctx.rng_for("clustering:gower").choice(famd.n, take, False))
                else:
                    chosen = np.arange(famd.n)
                rows = rows[chosen]
                points = gower_points(famd, chosen)
            else:
                points = prototype_points(famd, ctx.config.clustering.gamma)
            x, kept = leading(points, ctx.config.coverage.max_dims)
        source = method
        note = {
            "mixed_distance": method,
            "n_numeric": len(famd.numeric),
            "n_categorical": len(famd.categorical),
            "variance_kept": kept,
            "rare_value_columns": rare,
        }
        if method == "famd":
            note["k90"] = famd.k90
        if method == "kprototypes":
            note["gamma"] = ctx.config.clustering.gamma
    assert rows is not None
    if len(x) < MIN_ROWS or x.shape[1] < 1:
        return None
    config = ctx.config.coverage
    envelope = Envelope.fit(
        x, config.envelope_directions, config.envelope_quantile, ctx.rng_for("clustering:envelope")
    )
    return ClusterMatrix(
        x=x,
        rows=rows,
        source=source,
        envelope=envelope,
        lo=x.min(axis=0),
        hi=x.max(axis=0),
        note=note,
    )


def scores(famd: Famd, k: int, seed: int) -> Floats:
    """The rows on the first ``k`` directions of the FAMD matrix."""
    z = famd.z
    if not famd.truncated:
        left, singular, _ = np.linalg.svd(z, full_matrices=False)
        out: Floats = left[:, :k] * singular[:k]
        return out
    if blas_is_sound():
        left, singular, _ = randomized_svd(z, n_components=k, random_state=seed)
        return np.asarray(left * singular, dtype=np.float64)
    # The same steps without the library of ADR-0021: slower and right.
    width = min(k + OVERSAMPLE, min(z.shape))
    rng = np.random.default_rng(seed)
    basis = np.linalg.qr(product(z, rng.standard_normal((z.shape[1], width))))[0]
    for _ in range(POWER_ITERATIONS):
        other = np.linalg.qr(product(z.T, basis))[0]
        basis = np.linalg.qr(product(z, other))[0]
    _, _, directions = np.linalg.svd(product(basis.T, z), full_matrices=False)
    return product(z, directions[:k].T)


RARE_SHARE = 0.10
VARIANCE_KEPT = 0.90


def _indicators(famd: Famd, name: str) -> Floats:
    """The 0 and 1 columns of a category column. In the FAMD block a row that holds the value
    is above zero and every other row below."""
    block = famd.z[:, famd.groups[name]]
    out: Floats = (block > 0).astype(np.float64)
    return out


def rare_value_columns(famd: Famd) -> list[str]:
    """Category columns with a value that fewer than one row in ten holds. FAMD gives such a
    value a large weight, which can mislead the count of groups (proposal 0048)."""
    return [
        name for name in famd.categorical if _indicators(famd, name).mean(axis=0).min() < RARE_SHARE
    ]


def leading(points: Floats, max_dims: int) -> tuple[Floats, float]:
    """The points on their leading directions: as many as hold 90% of the variance, at most
    ``max_dims``. Also the share of the variance that is kept."""
    centred = points - points.mean(axis=0)
    left, singular, _ = np.linalg.svd(centred, full_matrices=False)
    power = singular**2
    total = float(power.sum())
    if total <= 0:
        return centred[:, :1], 0.0
    share = np.cumsum(power) / total
    k = min(int(np.searchsorted(share, VARIANCE_KEPT - 1e-12)) + 1, max_dims, len(singular))
    out: Floats = left[:, :k] * singular[:k]
    return out, float(share[k - 1])


def prototype_points(famd: Famd, gamma: float) -> Floats:
    """Rows as points whose squared distance is the dissimilarity of k-prototypes (Huang 1998):
    the squared difference of the standardised numbers, plus ``gamma`` for every category
    column in which two rows differ."""
    blocks = [famd.z[:, famd.groups[name]] for name in famd.numeric]
    blocks += [_indicators(famd, name) * np.sqrt(gamma / 2.0) for name in famd.categorical]
    out: Floats = np.hstack(blocks)
    return out


def _check_decomposition(matrix: Floats, values: Floats, vectors: Floats) -> None:
    """Raise when ``vectors`` and ``values`` do not give ``matrix`` back.

    The decomposition goes through the maths library of the machine, and the faulty one of
    ADR-0021 returns a wrong answer without a word. Three test vectors are multiplied both
    ways with ``linalg.product``, which costs little next to the decomposition."""
    probe = np.random.default_rng(0).standard_normal((len(matrix), 3))
    direct = product(matrix, probe)
    rebuilt = product(vectors, values[:, None] * product(vectors.T, probe))
    size = max(float(np.abs(direct).max()), 1e-300)
    if not np.isfinite(rebuilt).all() or float(np.abs(direct - rebuilt).max()) > 1e-6 * size:
        raise ArithmeticError(
            "The maths library of this machine decomposed a matrix wrongly, so the points for "
            "`mixed_distance = gower` can't be trusted. Use `famd` or `kprototypes`, or see the "
            "warning of the report on how to make the library sound."
        )


def gower_points(famd: Famd, chosen: Ints) -> Floats:
    """Rows as points whose squared distance is Gower's distance (1971): the mean over the
    columns of the difference of two rows, which for a number is its share of the range of the
    column and for a category 0 or 1. Gower showed that the square root of this distance can
    always be held by points, so classical scaling (principal coordinates) of it loses nothing,
    and k-means on the points keeps the sum of Gower distances to the centres small."""
    n = len(chosen)
    distance = np.zeros((n, n))
    for name in famd.numeric:
        values = famd.z[chosen, famd.groups[name][0]]
        reach = float(np.ptp(values))
        if reach > 0:
            distance += np.abs(values[:, None] - values[None, :]) / reach
    for name in famd.categorical:
        ones = _indicators(famd, name)[chosen]
        codes = ones.argmax(axis=1)
        distance += codes[:, None] != codes[None, :]
    distance /= max(len(famd.numeric) + len(famd.categorical), 1)
    squared = distance
    row = squared.mean(axis=0)
    centred = -0.5 * (squared - row[None, :] - row[:, None] + squared.mean())
    values, vectors = np.linalg.eigh(centred)
    _check_decomposition(centred, values, vectors)
    keep = values > 1e-9 * max(float(values.max()), 1e-300)
    out: Floats = vectors[:, keep][:, ::-1] * np.sqrt(values[keep][::-1])
    return out
