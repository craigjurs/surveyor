"""Regions of the coverage space as evidence, in the units of the data (R-03.5, SPEC-03 6)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.coverage import geometry
from surveyor.coverage.space import CoverageSpace

if TYPE_CHECKING:
    Floats = npt.NDArray[np.float64]

FIGURE_HOLE_PROBES = 400
FIGURE_GRID = (4, 40)
ROWS_PER_CELL = 10


def describe(space: CoverageSpace, points: Floats, **counts: Any) -> dict[str, Any]:
    """One region object: where the points are, and how large they are together.

    Without PCA the centre and the ranges are in original units. After PCA the centre is in
    original units and the ranges are principal component scores.
    """
    centre = space.to_original(points.mean(axis=0, keepdims=True))[0]
    region: dict[str, Any] = {
        **counts,
        "center": dict(zip(space.columns, centre.tolist(), strict=True)),
        "space": "pca" if space.pca_used else "original",
    }
    lo, hi = points.min(axis=0, keepdims=True), points.max(axis=0, keepdims=True)
    if space.pca_used:
        low, high = space.component_units(lo)[0], space.component_units(hi)[0]
        region["top_loadings"] = space.top_loadings()
    else:
        low, high = space.to_original(lo)[0], space.to_original(hi)[0]
    region["ranges"] = {
        name: [float(a), float(b)] for name, a, b in zip(space.names, low, high, strict=True)
    }
    return region


def all_rows_holes(ctx: SurveyContext, space: CoverageSpace) -> geometry.HoleAnalysis:
    """The hole analysis of all rows of the coverage space. Computed once per survey."""
    config = ctx.config.coverage
    return ctx.cache.get_or_compute(
        cache_keys.COVERAGE_HOLES,
        lambda: geometry.find_holes(
            space.u,
            hole_factor=config.hole_factor,
            n_directions=config.envelope_directions,
            quantile=config.envelope_quantile,
            grid_floor=config.grid_floor,
            rng=ctx.rng_for("coverage:holes"),
        ),
    )


def where(region: dict[str, Any], limit: int = 3) -> str:
    """A region's centre as text, for a summary: ``age near 41, income near 52,000``."""
    centre = list(region["center"].items())[:limit]
    return ", ".join(f"{name} near {value:,.3g}" for name, value in centre)


def figure(
    space: CoverageSpace, holes: geometry.HoleAnalysis, min_rows: int
) -> dict[str, Any] | None:
    """Where the rows are and where the hole probes are, in the first two dimensions.

    Rows are shown as the cells of a grid that hold at least ``min_rows`` rows, never one by one,
    so the figure holds counts and no row of the data (R-00.23).
    """
    if space.d < 2:
        return None
    bins = int(np.clip(np.sqrt(len(space.u) / ROWS_PER_CELL), *FIGURE_GRID))
    cells = np.minimum((space.u[:, :2] * bins).astype(np.intp), bins - 1)
    codes, counts = np.unique(cells[:, 0] * bins + cells[:, 1], return_counts=True)
    kept = codes[counts >= min_rows]
    centres = np.column_stack([kept // bins, kept % bins]).astype(np.float64)
    centres = (centres + 0.5) / bins
    probes = holes.hole_points[:FIGURE_HOLE_PROBES, :2]

    def axes(points: Floats) -> tuple[list[float], list[float]]:
        if space.pca_used or len(points) == 0:
            shown = points
        else:
            padded = np.full((len(points), space.d), 0.5)
            padded[:, :2] = points
            shown = space.to_original(padded)[:, :2]
        return shown[:, 0].tolist(), shown[:, 1].tolist()

    data_x, data_y = axes(centres)
    hole_x, hole_y = axes(probes)
    suffix = " (position in its range)" if space.pca_used else ""
    return {
        "title": "Where the rows are, and where they are missing",
        "kind": "scatter",
        "data": {
            "x_label": space.names[0] + suffix,
            "y_label": space.names[1] + suffix,
            "series": [
                {"name": f"Areas with at least {min_rows} rows", "x": data_x, "y": data_y},
                {"name": "Empty spots inside the data", "x": hole_x, "y": hole_y},
            ],
        },
    }
