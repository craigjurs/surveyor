"""cluster.tendency: is the data lumpy at all, or one even cloud?"""

from __future__ import annotations

from surveyor.checks.cluster._shared import NO_MATRIX, TASKS, build
from surveyor.clustering.structure import hopkins
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp


@register_check
class Tendency(Check):
    id = "cluster.tendency"
    version = "1.0.0"
    investigate = ("cluster-validity",)
    category = "information"
    title = "Tendency to form groups"
    applies_to = TASKS
    requires = frozenset()
    explanation = Explanation(
        what="Compares two distances. From an empty spot inside the data to the nearest row, "
        "and from a row to its nearest other row. One number, the Hopkins statistic, sums it "
        "up: 0.5 means an even cloud, values near 1 mean rows that huddle in groups.",
        why="A clustering method always returns groups, even for an even cloud. This check "
        "asks first whether there are any groups to find.",
        bad_means="The rows are spread about as evenly as random points. Groups that a "
        "method reports are then lines drawn through a cloud.",
        analogy="Guests at a party. If they stand in knots, a spot picked at random is "
        "usually far from anyone. If they are spread evenly through the room, it is as close "
        "to someone as the guests are to each other.",
        learn_more=["hopkins-statistic"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        matrix = build(ctx)
        if matrix is None:
            return self.skip(NO_MATRIX)
        found = hopkins(matrix, ctx.rng_for(self.id))
        if found is None:
            return self.skip("too few rows or empty spots inside the region the data covers")
        h = found["hopkins"]
        if h >= 0.75:
            reading = "the rows huddle in groups"
        elif h > 0.55:
            reading = "the rows are somewhat lumpy"
        elif h >= 0.45:
            reading = "the rows are spread about as evenly as random points"
        else:
            reading = "the rows are spread more evenly than random points, as on a grid"
        advice = []
        if h <= 0.55:
            advice.append(
                "Don't read groups from a clustering method as real segments here. If you "
                "need segments, cut the data by a rule you can explain, such as bands of a "
                "column."
            )
        return self.result(
            score=ramp(h, good=0.75, bad=0.55),
            summary=f"Hopkins statistic {h:.2f}: {reading}.",
            evidence={**found, **matrix.evidence()},
            recommendations=advice,
        )
