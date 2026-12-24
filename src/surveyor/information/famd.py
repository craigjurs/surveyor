"""The features as one weighted matrix, and its spectrum (SPEC-04 4.1, 4.2).

FAMD, factor analysis of mixed data (Pagès 2014), puts numeric and category columns on one
scale: a numeric column is standardised, and the indicator columns of a category column are
weighted so that the whole column counts about as much as one numeric column. With numeric
columns only, this is PCA on the correlation matrix.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.utils.extmath import randomized_svd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import blas_is_sound, product
from surveyor.core.schema import ColumnType
from surveyor.profile import NUMERIC, hashable, numeric_values

Floats = npt.NDArray[np.float64]

MAX_LEVELS = 50
"""A category column with more levels is left out of the matrix (SPEC-04 4.1)."""
FULL_SVD_LIMIT = 2000
RANDOMIZED_COMPONENTS = 200
OVERSAMPLE = 10
POWER_ITERATIONS = 4
MISSING_LEVEL = "__missing__"
CATEGORICAL = (ColumnType.CATEGORICAL, ColumnType.BOOLEAN)


@dataclass(frozen=True)
class Famd:
    z: Floats
    """Rows by encoded columns. Every column has mean 0."""
    groups: dict[str, list[int]]
    """Original column -> its columns in ``z``, in column order."""
    numeric: list[str]
    categorical: list[str]
    excluded: dict[str, str]
    """Feature columns that are not in the matrix, each with the reason."""
    n_imputed: dict[str, int]
    """Missing values filled per column: the median, or a level of their own."""
    singular: Floats
    """Singular values of ``z``, largest first. With ``truncated``, only the largest ones."""
    total_variance: float
    """The sum of all eigenvalues, also of those that ``singular`` does not hold."""
    truncated: bool
    rows: npt.NDArray[np.intp]
    """Positions of the rows of ``z`` in ``ctx.data``."""

    @property
    def n(self) -> int:
        return int(self.z.shape[0])

    @property
    def p_eff(self) -> int:
        """Original feature columns in the matrix, not encoded columns."""
        return len(self.groups)

    @property
    def eigenvalues(self) -> Floats:
        values: Floats = self.singular**2 / (self.n - 1)
        return values

    @property
    def ratios(self) -> Floats:
        """Share of the total variance that each direction explains."""
        values: Floats = self.eigenvalues / self.total_variance
        return values

    @property
    def k90(self) -> int | None:
        """Directions needed for 90% of the variance. None when the kept ones do not reach it."""
        reached = np.flatnonzero(np.cumsum(self.ratios) >= 0.90 - 1e-12)
        return int(reached[0]) + 1 if len(reached) else None

    def effective_rank(self, of: str = "eigenvalues") -> float:
        """Roy and Vetterli (2007): the exponential of the entropy of the spectrum, taken as
        shares that sum to 1. ``of`` is ``eigenvalues`` or ``singular_values``."""
        return effective_rank(self.eigenvalues if of == "eigenvalues" else self.singular)

    @property
    def participation_ratio(self) -> float:
        values = self.eigenvalues
        return float(values.sum() ** 2 / (values**2).sum())

    def numeric_block(self) -> Floats:
        """The standardised numeric columns alone."""
        index = [self.groups[name][0] for name in self.numeric]
        block: Floats = self.z[:, index]
        return block


def effective_rank(spectrum: Floats) -> float:
    """``exp`` of the entropy of the values as shares: p for p equal values, 1 for a single one."""
    kept = spectrum[spectrum > 0]
    if not len(kept):
        return 0.0
    q = kept / kept.sum()
    return float(np.exp(-(q * np.log(q)).sum()))


def feature_columns(ctx: SurveyContext) -> tuple[list[str], list[str], dict[str, str]]:
    """Numeric and category feature columns for the matrix, and those left out with the reason."""
    numeric, categorical, excluded = [], [], {}
    for name in ctx.feature_columns():
        column = ctx.schema[name]
        if column.inferred in NUMERIC:
            numeric.append(name)
        elif column.inferred in CATEGORICAL:
            if column.n_unique > MAX_LEVELS:
                excluded[name] = f"more than {MAX_LEVELS} levels"
            else:
                categorical.append(name)
    return numeric, categorical, excluded


def largest_singular_values(z: Floats, k: int, seed: int) -> Floats:
    """The ``k`` largest singular values of ``z`` by a randomized decomposition (Halko,
    Martinsson and Tropp 2011). scikit-learn's function multiplies through BLAS, so on a machine
    with the faulty library of ADR-0021 the same steps are made with ``linalg.product``, which
    is slower and right."""
    if blas_is_sound():
        found: Floats = np.asarray(
            randomized_svd(z, n_components=k, random_state=seed)[1], dtype=np.float64
        )
        return found
    width = min(k + OVERSAMPLE, min(z.shape))
    rng = np.random.default_rng(seed)
    basis = np.linalg.qr(product(z, rng.standard_normal((z.shape[1], width))))[0]
    for _ in range(POWER_ITERATIONS):
        other = np.linalg.qr(product(z.T, basis))[0]
        basis = np.linalg.qr(product(z, other))[0]
    small = product(basis.T, z)
    values: Floats = np.linalg.svd(small, compute_uv=False)[:k]
    return values


def build_matrix(ctx: SurveyContext) -> Famd | None:
    """The FAMD matrix of this survey, or None when no feature column can be used."""
    return ctx.cache.get_or_compute(cache_keys.FAMD_MATRIX, lambda: _build(ctx))


def _build(ctx: SurveyContext) -> Famd | None:
    numeric, categorical, excluded = feature_columns(ctx)
    frame = ctx.sample(ctx.config.information.max_rows, "information")
    n = len(frame)
    if n < 3 or not (numeric or categorical):
        return None

    blocks: list[Floats] = []
    groups: dict[str, list[int]] = {}
    imputed: dict[str, int] = {}
    kept_numeric: list[str] = []
    kept_categorical: list[str] = []
    width = 0
    for name in ctx.feature_columns():
        if name in numeric:
            block, n_missing = _numeric_block(frame[name], ctx.config.io.thousands)
        elif name in categorical:
            block, n_missing = _category_block(frame[name])
        else:
            continue
        if block is None:
            excluded[name] = "one value only in the rows looked at"
            continue
        (kept_numeric if name in numeric else kept_categorical).append(name)
        if n_missing:
            imputed[name] = n_missing
        groups[name] = list(range(width, width + block.shape[1]))
        width += block.shape[1]
        blocks.append(block)
    if not blocks:
        return None

    z = np.ascontiguousarray(np.hstack(blocks))
    total = float((z**2).sum() / (n - 1))
    truncated = min(z.shape) > FULL_SVD_LIMIT
    if truncated:
        seed = int(ctx.rng_for("information:svd").integers(0, 2**31 - 1))
        k = min(RANDOMIZED_COMPONENTS, z.shape[1])
        singular = largest_singular_values(z, k, seed)
    else:
        singular = np.linalg.svd(z, compute_uv=False)
    return Famd(
        z=z,
        groups=groups,
        numeric=kept_numeric,
        categorical=kept_categorical,
        excluded=excluded,
        n_imputed=imputed,
        singular=np.asarray(singular, dtype=np.float64),
        total_variance=total,
        truncated=truncated,
        rows=np.flatnonzero(ctx.data.index.isin(frame.index))
        if len(frame) < len(ctx.data)
        else np.arange(len(ctx.data), dtype=np.intp),
    )


def _numeric_block(column: pd.Series[Any], thousands: str | None) -> tuple[Floats | None, int]:
    values = numeric_values(column, thousands).to_numpy(dtype=np.float64, copy=True)
    values[~np.isfinite(values)] = np.nan
    missing = np.isnan(values)
    if missing.all():
        return None, 0
    values[missing] = np.nanmedian(values)
    spread = values.std(ddof=1)
    if not spread > 0:
        return None, 0
    return ((values - values.mean()) / spread)[:, None], int(missing.sum())


def _category_block(column: pd.Series[Any]) -> tuple[Floats | None, int]:
    codes, levels = pd.factorize(hashable(column), sort=True)
    n_missing = int((codes < 0).sum())
    k = len(levels) + bool(n_missing)
    if k < 2:
        return None, 0
    codes = np.where(codes < 0, k - 1, codes)  # missing values are a level of their own
    indicators = np.zeros((len(codes), k))
    indicators[np.arange(len(codes)), codes] = 1.0
    p = indicators.mean(axis=0)
    block: Floats = (indicators - p) / np.sqrt(p) / np.sqrt(k - 1)
    return block, n_missing


def evidence(famd: Famd) -> dict[str, Any]:
    """What every check that reads the matrix says about how it was built."""
    out: dict[str, Any] = {
        "n_rows_used": famd.n,
        "n_numeric": len(famd.numeric),
        "n_categorical": len(famd.categorical),
        "n_encoded_columns": int(famd.z.shape[1]),
    }
    if famd.excluded:
        out["excluded_columns"] = dict(famd.excluded)
    if famd.n_imputed:
        out["imputed_values"] = dict(famd.n_imputed)
    if famd.truncated:
        out["truncated_to"] = len(famd.singular)
    return out
