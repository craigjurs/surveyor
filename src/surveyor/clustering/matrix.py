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
    """``coverage_space`` or ``famd``."""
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
        k = min(famd.k90 or len(famd.singular), ctx.config.coverage.max_dims, len(famd.singular))
        if k < 1:
            return None
        seed = int(ctx.rng_for("clustering:matrix").integers(0, 2**31 - 1))
        x, rows, source = scores(famd, k, seed), np.asarray(famd.rows, dtype=np.intp), "famd"
        note = {
            "n_numeric": len(famd.numeric),
            "n_categorical": len(famd.categorical),
            "k90": famd.k90,
            "variance_kept": float(famd.ratios[:k].sum()),
        }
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
