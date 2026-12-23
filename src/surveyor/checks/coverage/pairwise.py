"""coverage.pairwise: empty regions that show when two features are looked at together."""

from __future__ import annotations

from itertools import combinations
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression

from surveyor.checks._common import percent
from surveyor.checks.coverage.holes import COVERAGE_TASKS, NO_SPACE
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.coverage import geometry
from surveyor.coverage.space import CoverageSpace, build_space
from surveyor.models.prep import target_values

if TYPE_CHECKING:
    Floats = npt.NDArray[np.float64]

PAIR_PROBE_POWER = 10
PAIR_DIRECTIONS = 64
PAIR_REGION_EPS = 2.0 / 2 ** (PAIR_PROBE_POWER / 2)
"""Twice the usual distance between two of the 1,024 probes of a pair. With many rows the ruler
is shorter than that, and hole probes would never join into a region."""
RANK_ROWS = 10_000
WORST_PAIRS = 5
SCORED_QUANTILE = 0.9


def target_information(ctx: SurveyContext, space: CoverageSpace, name: str) -> Floats | None:
    """Mutual information of each kept column with the target, or None without a usable target."""
    supervised = (TaskType.CLASSIFICATION, TaskType.REGRESSION)
    if ctx.task.type not in supervised or ctx.task.target is None:
        return None
    rng = ctx.rng_for(f"{name}:rank")
    rows = np.arange(len(space.u))
    if len(rows) > RANK_ROWS:
        rows = np.sort(rng.choice(len(rows), size=RANK_ROWS, replace=False))
    y, _ = target_values(ctx, ctx.data.iloc[space.rows[rows]])
    known = ~np.isnan(y)
    if known.sum() < 10 or len(np.unique(y[known])) < 2:
        return None
    estimate = (
        mutual_info_classif if ctx.task.type is TaskType.CLASSIFICATION else mutual_info_regression
    )
    seed = int(rng.integers(0, 2**31 - 1))
    scores: Floats = estimate(space.scaled[rows][known], y[known], random_state=seed)
    return scores


@register_check
class Pairwise(Check):
    id = "coverage.pairwise"
    version = "1.0.0"
    investigate = ("hole-characterisation",)
    category = "coverage"
    title = "Empty regions in pairs of features"
    applies_to = COVERAGE_TASKS
    requires = frozenset({"numeric>=2"})
    config_defaults = {"good_hole_fraction": 0.05, "bad_hole_fraction": 0.35}  # noqa: RUF012
    explanation = Explanation(
        what="Looks at the features two at a time and searches each pair for empty regions "
        "inside the data.",
        why="With many features, everything is far from everything, and a simple gap can't be "
        "seen. Two features at a time, the same gap is plain.",
        bad_means="Several pairs of features have combinations of values that never occur "
        "together in the data, although they lie between combinations that do.",
        analogy="A table of height against weight with a blank patch in the middle: both "
        "columns look complete, and only the two together show what is missing.",
        learn_more=["coverage-holes", "curse-of-dimensionality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        space = build_space(ctx)
        if space is None:
            return self.skip(NO_SPACE)
        p = self.params(ctx)
        config = ctx.config.coverage
        information = target_information(ctx, space, self.id)
        rank = space.scaled.var(axis=0) if information is None else information
        pairs = sorted(
            combinations(range(len(space.columns)), 2),
            key=lambda pair: (
                -max(rank[pair[0]], rank[pair[1]]),
                -min(rank[pair[0]], rank[pair[1]]),
                pair,
            ),
        )[: config.max_pairs]

        rng = ctx.rng_for(self.id)
        results: list[dict[str, Any]] = []
        for a, b in pairs:
            found = geometry.find_holes(
                space.scaled[:, [a, b]],
                hole_factor=config.hole_factor,
                n_directions=PAIR_DIRECTIONS,
                quantile=config.envelope_quantile,
                grid_floor=config.grid_floor,
                rng=rng,
                power=PAIR_PROBE_POWER,
                min_region_eps=PAIR_REGION_EPS,
            )
            entry: dict[str, Any] = {
                "features": [space.columns[a], space.columns[b]],
                "hole_fraction": found.hole_fraction,
                "n_inside_probes": found.n_inside,
            }
            if found.regions:
                points = found.hole_points[found.regions[0].probes]
                original = space.scaler.keep([a, b]).unscale(points)
                low, high = original.min(axis=0), original.max(axis=0)
                centre = space.scaler.keep([a, b]).unscale(points.mean(axis=0, keepdims=True))[0]
                names = entry["features"]
                entry["largest_region"] = {
                    "volume_share": len(points) / max(found.n_inside, 1),
                    "n_probes": len(points),
                    "center": dict(zip(names, centre.tolist(), strict=True)),
                    "ranges": {
                        n: [float(x), float(y)] for n, x, y in zip(names, low, high, strict=True)
                    },
                    "space": "original",
                }
            results.append(entry)

        fractions = np.array([entry["hole_fraction"] for entry in results])
        scored = float(np.quantile(fractions, SCORED_QUANTILE))
        worst = sorted(results, key=lambda entry: -entry["hole_fraction"])[:WORST_PAIRS]
        top = worst[0]
        if top["hole_fraction"] > p["good_hole_fraction"]:
            empty = f"{percent(top['hole_fraction'])} of the area inside the data has no rows."
            pair = f"{top['features'][0]} with {top['features'][1]}"
            if len(results) == 1:
                summary = f"For {pair}, {empty}"
            else:
                summary = f"Of {len(results)} pairs of features, the emptiest is {pair}: {empty}"
            if scored <= p["good_hole_fraction"]:
                summary += " Nearly all other pairs are full, so the score stays high."
            advice = [
                f"Plot {top['features'][0]} against {top['features'][1]} and find out whether "
                "the missing combinations can occur in use."
            ]
        else:
            summary = (
                f"No pair of features, of {len(results)} looked at, has a notable empty region."
            )
            advice = []
        return self.result(
            score=ramp(scored, p["good_hole_fraction"], p["bad_hole_fraction"]),
            summary=summary,
            evidence={
                "n_pairs": len(results),
                "n_possible_pairs": len(space.columns) * (len(space.columns) - 1) // 2,
                "ranked_by": "variance" if information is None else "mutual_information",
                "hole_fraction_q90": scored,
                "hole_fraction_max": float(fractions.max()),
                "worst_pairs": worst,
                **{
                    k: v
                    for k, v in space.evidence().items()
                    if k not in ("dimension", "pca_used", "explained_variance")
                },
                "dimension": 2,
                "pca_used": False,
                "explained_variance": 1.0,
            },
            recommendations=advice,
        )
