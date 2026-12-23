"""coverage.density: is the data piled into a small part of the area it spans?"""

from __future__ import annotations

import numpy as np
from scipy import stats

from surveyor.checks._common import percent
from surveyor.checks.coverage.holes import COVERAGE_TASKS, NO_SPACE
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.coverage import geometry, regions
from surveyor.coverage.space import build_space

TOP_CELLS = 0.05
DENSE_QUANTILE = 0.999
MIN_DENSE_ROWS = 10
MIN_CELLS = round(1 / TOP_CELLS)
"""With fewer cells, "the fullest 5% of the cells" is less than one cell."""
CONFIDENCE = 0.75


@register_check
class Density(Check):
    id = "coverage.density"
    version = "1.0.0"
    investigate = ("density-review",)
    category = "coverage"
    title = "Crowded regions"
    applies_to = COVERAGE_TASKS
    requires = frozenset({"numeric>=2"})
    config_defaults = {"good_excess": 0.15, "bad_excess": 0.60}  # noqa: RUF012
    explanation = Explanation(
        what="Divides the area that the data spans into small cells of equal size and measures "
        "how much of the data sits in the fullest 5% of them, compared with data spread evenly.",
        why="When most rows describe nearly the same case, the data is smaller than its row "
        "count says, and a model learns that one case at the cost of the others.",
        bad_means="A large share of the rows is piled into a small region. The rest of the area "
        "is covered by few rows.",
        analogy="A map with a thousand photos of one street and three of the rest of the town.",
        learn_more=["coverage-holes", "sobol-sequences"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        space = build_space(ctx)
        if space is None:
            return self.skip(NO_SPACE)
        p = self.params(ctx)
        found = regions.all_rows_holes(ctx, space)
        cells = found.probes.inside_points
        if len(cells) < MIN_CELLS:
            return self.skip(
                f"fewer than {MIN_CELLS} test points fell inside the area that the data spans"
            )
        n = len(space.u)
        counts, cell_of_row = geometry.cell_counts(cells, space.u)
        expected = n / len(cells)
        top5 = geometry.top_share(counts, TOP_CELLS)

        rng = ctx.rng_for(self.id)
        even = geometry.uniform_inside(found.envelope, space.d, n, rng)
        top5_uniform = (
            geometry.top_share(geometry.cell_counts(cells, even)[0], TOP_CELLS)
            if len(even)
            else TOP_CELLS
        )
        excess = top5 - top5_uniform

        limit = max(float(stats.poisson.ppf(DENSE_QUANTILE, expected)), MIN_DENSE_ROWS - 1)
        dense = np.flatnonzero(counts > limit)
        groups = geometry.regions(cells[dense], geometry.REGION_EPS * found.tau, min_samples=1)
        described = []
        for group in groups:
            members = np.isin(cell_of_row, dense[group.probes])
            described.append(
                regions.describe(
                    space,
                    space.u[members],
                    row_share=float(members.mean()),
                    n_rows=int(members.sum()),
                )
            )
        described.sort(key=lambda region: -region["n_rows"])
        described = described[: geometry.MAX_REGIONS]

        summary = (
            f"The fullest 5% of the area holds {percent(top5)} of the rows. Evenly spread data "
            f"would put {percent(top5_uniform)} there."
        )
        advice = []
        if described and excess > p["good_excess"]:
            summary += (
                f" The most crowded region holds {percent(described[0]['row_share'])} of the "
                f"rows, around {regions.where(described[0])}."
            )
            advice.append(
                "Find out why so many rows are alike, for example repeated measurements or a "
                "default value. If they describe the same case many times, weight or thin them."
            )
        enough = found.probes.enough and len(even) == n
        return self.result(
            score=ramp(excess, p["good_excess"], p["bad_excess"]),
            confidence=CONFIDENCE if enough else min(CONFIDENCE, 0.5),
            summary=summary,
            evidence={
                "top5_share": top5,
                "top5_uniform": top5_uniform,
                "excess": excess,
                "gini": geometry.gini(counts),
                "expected_rows_per_cell": expected,
                "dense_cell_limit": limit,
                "n_dense_cells": len(dense),
                "n_cells": len(cells),
                "uniform_rows": len(even),
                "regions": described,
                **space.evidence(),
            },
            recommendations=advice,
        )
