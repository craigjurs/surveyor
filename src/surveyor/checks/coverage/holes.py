"""coverage.holes: are there empty regions inside the data?"""

from __future__ import annotations

from surveyor.checks._common import percent
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.coverage import geometry, regions
from surveyor.coverage.space import CoverageSpace, build_space, left_out_sentence

COVERAGE_TASKS = frozenset(
    {
        TaskType.CLASSIFICATION,
        TaskType.REGRESSION,
        TaskType.CLUSTERING,
        TaskType.REPRESENTATION,
        TaskType.ANY,
    }
)
NO_SPACE = "needs at least 2 numeric feature columns that vary"


def space_confidence(space: CoverageSpace, enough_probes: bool = True) -> float:
    """How far to trust a result in this space (SPEC-03 4.5.1, 4.4)."""
    confidence = 1.0
    if space.pca_used and space.explained_variance < 0.8:
        confidence = min(confidence, 0.5)
    if space.d >= 7:
        confidence = min(confidence, 0.75)
    if not enough_probes:
        confidence = min(confidence, 0.5)
    return confidence


@register_check
class Holes(Check):
    id = "coverage.holes"
    version = "1.0.0"
    investigate = ("hole-characterisation",)
    category = "coverage"
    title = "Empty regions inside the data"
    applies_to = COVERAGE_TASKS
    requires = frozenset({"numeric>=2"})
    config_defaults = {"good_hole_fraction": 0.02, "bad_hole_fraction": 0.25}  # noqa: RUF012
    explanation = Explanation(
        what="Drops evenly spaced test points over the area that the data spans, and counts how "
        "many of them are far from every row.",
        why="A model has nothing to learn from in an empty region. If real cases fall there "
        "later, its answers are guesses.",
        bad_means="A notable part of the area inside the data has no rows. Predictions for "
        "cases in those regions can't be trusted.",
        analogy="Evenly spaced weather stations on a map: a station with no town anywhere near "
        "it marks a gap in what you know.",
        learn_more=["coverage-holes", "sobol-sequences", "curse-of-dimensionality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        space = build_space(ctx)
        if space is None:
            return self.skip(NO_SPACE)
        p = self.params(ctx)
        found = regions.all_rows_holes(ctx, space)
        points = found.hole_points
        described = [
            regions.describe(
                space,
                points[region.probes],
                volume_share=len(region.probes) / max(found.n_inside, 1),
                n_probes=len(region.probes),
            )
            for region in found.regions[: geometry.MAX_REGIONS]
        ]
        fraction = found.hole_fraction
        if described:
            summary = (
                f"{percent(fraction)} of the area inside the data is far from every row. The "
                f"largest empty region covers {percent(described[0]['volume_share'])} of the "
                f"area, around {regions.where(described[0])}."
            )
            advice = [
                "Find out whether cases in the empty regions can occur. If they can, collect "
                "rows there, or don't use the model for such cases."
            ]
        elif fraction > 0:
            summary = (
                f"{percent(fraction)} of the area inside the data is far from every row, in "
                "scattered spots that form no region."
            )
            advice = []
        else:
            summary = "No empty regions were found inside the area that the data spans."
            advice = []
        if not found.probes.enough:
            summary += " Few test points fell inside the data, so this result is uncertain."
        summary += left_out_sentence(space.left_out)
        evidence = {
            "hole_fraction": fraction,
            "n_inside_probes": found.n_inside,
            "n_probes": len(found.probes.points),
            "tau": found.tau,
            "n_regions": len(found.regions),
            "regions": described,
            **space.evidence(),
        }
        drawn = regions.figure(space, found, ctx.config.privacy.min_label_count)
        if drawn is not None:
            evidence["_figures"] = [drawn]
        return self.result(
            score=ramp(fraction, p["good_hole_fraction"], p["bad_hole_fraction"]),
            confidence=space_confidence(space, found.probes.enough),
            summary=summary,
            evidence=evidence,
            recommendations=advice,
        )
