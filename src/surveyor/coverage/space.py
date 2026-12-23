"""The coverage space: the numeric features on one scale, in at most ``max_dims`` dimensions.

Every numeric coverage check works in this space (SPEC-03 4.1), so it is built once per survey.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import product
from surveyor.profile import numeric_values

if TYPE_CHECKING:
    Floats = npt.NDArray[np.float64]
    Ints = npt.NDArray[np.intp]

CLIP = (0.005, 0.995)
KEEP_VARIANCE = 0.90
MIN_COLUMNS = 2
TOP_LOADINGS = 3


def long_tailed(values: Floats) -> bool:
    """The rule of ``quality.outliers`` for a long tail: no negative value, quartile skewness
    above 0.2, and tails that are more even on a log scale."""
    from surveyor.checks.quality.outliers import LONG_TAIL, quartile_skewness, tail_ratio

    finite = values[np.isfinite(values)]
    positive = finite[finite > 0]
    if not len(finite) or finite.min() < 0 or not len(positive):
        return False
    return bool(
        quartile_skewness(finite) > LONG_TAIL and tail_ratio(np.log(positive)) < tail_ratio(finite)
    )


@dataclass(frozen=True)
class Scaler:
    """Robust min-max scaling: clip to the 0.5% and 99.5% quantiles, then map to [0, 1].

    A column with a ``floor`` is scaled on its logarithms. Values below the floor, which is the
    column's smallest positive value, count as the floor.
    """

    lo: Floats
    hi: Floats
    floor: Floats | None = None
    """One entry per column: the smallest positive value of a column on a log scale, else NaN."""

    @classmethod
    def fit(cls, x: Floats, log_tails: bool = False) -> Scaler:
        floor = None
        if log_tails and len(x):
            floor = np.full(x.shape[1], np.nan)
            for j in range(x.shape[1]):
                if long_tailed(x[:, j]):
                    floor[j] = x[:, j][x[:, j] > 0].min()
            floor = floor if np.isfinite(floor).any() else None
        lo, hi = np.quantile(cls(np.zeros(0), np.zeros(0), floor)._forward(x), CLIP, axis=0)
        return cls(np.asarray(lo, dtype=np.float64), np.asarray(hi, dtype=np.float64), floor)

    @property
    def logged(self) -> npt.NDArray[np.bool_]:
        if self.floor is None:
            return np.zeros(len(self.lo), dtype=bool)
        return np.isfinite(self.floor)

    def _forward(self, x: Floats) -> Floats:
        if self.floor is None:
            return x
        on_log = np.isfinite(self.floor)
        out = np.array(x, dtype=np.float64)
        out[:, on_log] = np.log(np.maximum(out[:, on_log], self.floor[on_log]))
        return out

    @property
    def usable(self) -> npt.NDArray[np.bool_]:
        return self.hi > self.lo

    def keep(self, columns: Any) -> Scaler:
        floor = None if self.floor is None else self.floor[columns]
        return Scaler(self.lo[columns], self.hi[columns], floor)

    def scale(self, x: Floats, clip: bool = True) -> Floats:
        u = (self._forward(x) - self.lo) / (self.hi - self.lo)
        return np.clip(u, 0.0, 1.0) if clip else u

    def unscale(self, u: Floats) -> Floats:
        x = self.lo + u * (self.hi - self.lo)
        if self.floor is not None:
            on_log = np.isfinite(self.floor)
            x = np.array(x, dtype=np.float64)
            x[..., on_log] = np.exp(x[..., on_log])
        return x


@dataclass(frozen=True)
class CoverageSpace:
    """Rows of the data as points in the unit cube, with the way back to original units."""

    u: Floats
    """n x d, every value in [0, 1]."""
    scaled: Floats
    """n x d0: the kept columns after scaling, before any PCA. Equal to ``u`` without PCA."""
    rows: Ints
    """Positions in ``ctx.data`` of the rows in ``u``."""
    columns: list[str]
    """The numeric columns that were kept."""
    names: list[str]
    """One name per dimension of ``u``: the columns, or ``PC1``, ``PC2`` ... after PCA."""
    scaler: Scaler
    medians: Floats
    pca_used: bool = False
    explained_variance: float = 1.0
    mean: Floats | None = None
    components: Floats | None = None
    """k x d0, rows are the kept principal directions."""
    component_scaler: Scaler | None = None
    dropped_columns: list[str] = field(default_factory=list)
    dropped_missing_rows: int = 0
    imputed: bool = False
    sample_rows: int = 0
    total_rows: int = 0
    left_out: dict[str, str] = field(default_factory=dict)
    """Numeric columns kept out of the space by the settings, each with the reason."""

    @property
    def d(self) -> int:
        return int(self.u.shape[1])

    def transform(self, x: Floats, clip: bool = True) -> Floats:
        """Rows in original units (one column per kept column) as points of this space."""
        scaled = self.scaler.scale(x, clip=clip)
        if self.components is None or self.mean is None or self.component_scaler is None:
            return scaled
        return self.component_scaler.scale(
            product(scaled - self.mean, self.components.T), clip=clip
        )

    def to_scaled(self, u: Floats) -> Floats:
        """Points of this space on the scaled columns. After PCA this is an approximation."""
        if self.components is None or self.mean is None or self.component_scaler is None:
            return u
        return self.mean + product(self.component_scaler.unscale(u), self.components)

    def to_original(self, u: Floats) -> Floats:
        """Points of this space in original units, one column per kept column."""
        return self.scaler.unscale(self.to_scaled(u))

    def component_units(self, u: Floats) -> Floats:
        """Points as principal component scores. Only after PCA."""
        if self.component_scaler is None:
            raise ValueError("this space has no principal components")
        return self.component_scaler.unscale(u)

    def top_loadings(self) -> dict[str, list[list[Any]]]:
        """For each component, the three original columns that weigh most in it."""
        if self.components is None:
            return {}
        out: dict[str, list[list[Any]]] = {}
        for name, row in zip(self.names, self.components, strict=True):
            order = np.argsort(-np.abs(row), kind="stable")[:TOP_LOADINGS]
            out[name] = [[self.columns[i], float(row[i])] for i in order]
        return out

    def evidence(self) -> dict[str, Any]:
        """The keys that every coverage check reports (R-03.8)."""
        note: dict[str, Any] = {
            "dimension": self.d,
            "pca_used": self.pca_used,
            "explained_variance": self.explained_variance,
            "n_input_columns": len(self.columns),
            "rows_used": len(self.u),
            "dropped_missing_rows": self.dropped_missing_rows,
            "imputed": self.imputed,
        }
        if self.dropped_columns:
            note["dropped_columns"] = self.dropped_columns
        if self.left_out:
            note["left_out_columns"] = self.left_out
        if self.scaler.logged.any():
            note["log_scaled_columns"] = [
                name
                for name, on_log in zip(self.columns, self.scaler.logged, strict=True)
                if on_log
            ]
        if self.sample_rows < self.total_rows:
            note.update(sampled=True, sample_rows=self.sample_rows, total_rows=self.total_rows)
        return note


def left_out_sentence(left_out: dict[str, str]) -> str:
    """One sentence that names the columns kept out of the gap search, grouped by reason."""
    if not left_out:
        return ""
    reasons: dict[str, list[str]] = {}
    for name, reason in left_out.items():
        reasons.setdefault(reason, []).append(name)
    parts = []
    for reason, names in reasons.items():
        more = f" and {len(names) - 5} more" if len(names) > 5 else ""
        parts.append(f"{', '.join(names[:5])}{more} ({reason})")
    return f" Left out of the gap search: {'; '.join(parts)}."


def numeric_column(ctx: SurveyContext, name: str) -> pd.Series[Any]:
    """One column as float64. The same cached values as ``surveyor.checks._common`` gives, which
    this module can't import without a circle."""
    return ctx.cache.get_or_compute(
        f"{cache_keys.NUMERIC}:{name}",
        lambda: numeric_values(ctx.data[name], ctx.config.io.thousands),
    )


def numeric_features(ctx: SurveyContext) -> list[str]:
    """Numeric columns that a model could learn from: not the target, the time column, a group
    column or an identifier."""
    features = set(ctx.feature_columns())
    return [name for name in ctx.numeric_columns() if name in features]


def counted_columns(ctx: SurveyContext) -> list[str]:
    """Numeric feature columns with so few distinct values that they are counted like categories."""
    most = ctx.config.coverage.counted_levels
    return [name for name in numeric_features(ctx) if ctx.schema[name].n_unique <= most]


def left_out(ctx: SurveyContext) -> dict[str, str]:
    """Numeric feature columns that are kept out of the numeric space, each with the reason."""
    config = ctx.config.coverage
    out: dict[str, str] = {}
    n = max(len(ctx.data), 1)
    for name in numeric_features(ctx):
        column = ctx.schema[name]
        if column.n_unique <= config.counted_levels:
            out[name] = "few distinct values: counted like a category"
        elif column.missing_rate > config.max_missing_rate:
            out[name] = "mostly missing"
        elif config.max_mode_share < 1.0:
            top = numeric_column(ctx, name).value_counts(dropna=True)
            if len(top) and top.iloc[0] / n > config.max_mode_share:
                out[name] = "one value fills most rows"
    return out


def input_columns(ctx: SurveyContext) -> list[str]:
    """The numeric feature columns that span the coverage space."""
    skipped = left_out(ctx)
    return [name for name in numeric_features(ctx) if name not in skipped]


def numeric_frame(ctx: SurveyContext, frame: pd.DataFrame, columns: list[str]) -> Floats:
    """The columns of ``frame`` as float64, with every value that is not finite as NaN."""
    parts = [numeric_column(ctx, name).loc[frame.index] for name in columns]
    x = np.column_stack([p.to_numpy(dtype=np.float64) for p in parts])
    x[~np.isfinite(x)] = np.nan
    return x


def build_space(ctx: SurveyContext) -> CoverageSpace | None:
    """The coverage space of this survey, or None with fewer than two usable numeric columns."""
    return ctx.cache.get_or_compute(cache_keys.COVERAGE_SPACE, lambda: _build(ctx))


def _build(ctx: SurveyContext) -> CoverageSpace | None:
    columns = input_columns(ctx)
    if len(columns) < MIN_COLUMNS:
        return None
    config = ctx.config.coverage
    frame = ctx.sample(config.max_rows, "coverage")
    x = numeric_frame(ctx, frame, columns)
    all_missing = np.isnan(x).all(axis=0)
    dropped = [name for name, gone in zip(columns, all_missing, strict=True) if gone]
    columns = [name for name, gone in zip(columns, all_missing, strict=True) if not gone]
    x = x[:, ~all_missing]
    if len(columns) < MIN_COLUMNS:
        return None
    medians = np.nanmedian(x, axis=0)
    incomplete = np.isnan(x).any(axis=1)
    imputed = bool(incomplete.mean() > 0.5)
    positions = np.flatnonzero(ctx.data.index.isin(frame.index))
    if imputed:
        x = np.where(np.isnan(x), medians, x)
        dropped_rows = 0
    else:
        x, positions = x[~incomplete], positions[~incomplete]
        dropped_rows = int(incomplete.sum())
    if len(x) < MIN_COLUMNS:
        return None

    scaler = Scaler.fit(x, ctx.config.coverage.log_long_tails)
    usable = scaler.usable
    dropped += [name for name, ok in zip(columns, usable, strict=True) if not ok]
    columns = [name for name, ok in zip(columns, usable, strict=True) if ok]
    if len(columns) < MIN_COLUMNS:
        return None
    scaler, medians = scaler.keep(usable), medians[usable]
    scaled = scaler.scale(x[:, usable])
    common: dict[str, Any] = {
        "scaled": scaled,
        "rows": positions,
        "columns": columns,
        "scaler": scaler,
        "medians": medians,
        "dropped_columns": dropped,
        "dropped_missing_rows": dropped_rows,
        "imputed": imputed,
        "sample_rows": len(frame),
        "total_rows": len(ctx.data),
        "left_out": left_out(ctx),
    }
    if len(columns) <= config.max_dims:
        return CoverageSpace(u=scaled, names=list(columns), **common)

    mean = scaled.mean(axis=0)
    _, singular, directions = np.linalg.svd(scaled - mean, full_matrices=False)
    variance = singular**2
    share = np.cumsum(variance) / variance.sum()
    k = min(int(np.searchsorted(share, KEEP_VARIANCE - 1e-12) + 1), config.max_dims)
    components = _fixed_signs(directions[:k])
    scores = product(scaled - mean, components.T)
    component_scaler = Scaler.fit(scores)
    keep = component_scaler.usable
    components, component_scaler = components[keep], component_scaler.keep(keep)
    if len(components) < MIN_COLUMNS:
        return None
    return CoverageSpace(
        u=component_scaler.scale(scores[:, keep]),
        names=[f"PC{i + 1}" for i in range(len(components))],
        pca_used=True,
        explained_variance=float(variance[: len(keep)][keep].sum() / variance.sum()),
        mean=mean,
        components=components,
        component_scaler=component_scaler,
        **common,
    )


def _fixed_signs(directions: Floats) -> Floats:
    """Each direction with its largest weight positive, so that a rerun gives the same axes."""
    largest = np.abs(directions).argmax(axis=1)
    signs = np.sign(directions[np.arange(len(directions)), largest])
    signs[signs == 0] = 1.0
    out: Floats = directions * signs[:, None]
    return out
