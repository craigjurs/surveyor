"""cluster.stability: do the same groups come back from another part of the data?"""

from __future__ import annotations

from surveyor.checks.cluster._shared import NO_MATRIX, TASKS, build, structure
from surveyor.checks.cluster.structure import NO_GROUPS_CAP
from surveyor.clustering.structure import stability
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp


@register_check
class Stability(Check):
    id = "cluster.stability"
    version = "1.0.0"
    investigate = ("cluster-validity",)
    category = "information"
    title = "Stability of the groups"
    applies_to = TASKS
    requires = frozenset()
    explanation = Explanation(
        what="Draws two parts of the rows, 80% each, and groups each part separately. Then it "
        "looks at the rows that are in both parts: were they put together both times? The "
        "adjusted Rand index says how often, where 1 is always and 0 is no more than chance. "
        "This is repeated ten times.",
        why="Groups that are really in the data come back whichever rows you happen to "
        "hold. Groups that change with the sample are made by the method, not found by it.",
        bad_means="A different sample gives different groups. Segments built on this data "
        "would not hold for next month's data.",
        analogy="Two people sort the same box of buttons without talking. If they end up "
        "with the same piles, the piles are real.",
        learn_more=["cluster-stability"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        matrix = build(ctx)
        if matrix is None:
            return self.skip(NO_MATRIX)
        found = structure(ctx, matrix)
        if found is None:
            return self.skip("needs at least 3 distinct rows")
        k = found.k_star
        result = stability(matrix, k, ctx.config.clustering.bootstrap, ctx.rng_for(self.id))
        ari = result["mean_ari"]
        if ari >= 0.80:
            reading = "the same groups come back from different parts of the data"
        elif ari >= 0.40:
            reading = "the groups partly change with the rows that are drawn"
        else:
            reading = "different parts of the data give different groups"
        advice = []
        if ari < 0.80:
            advice.append(
                "Try fewer groups, or leave out features that are mostly noise, and see "
                "whether the groups hold better."
            )
        if found.k_gap == 1:
            advice.append(
                "The gap statistic found one group, so this tests the split that the "
                "silhouette liked best. An even cloud is cut the same way every time, so "
                "stable groups are no sign of real ones here, and the score is held at "
                f"{NO_GROUPS_CAP}."
            )
        score = ramp(ari, good=0.80, bad=0.40)
        if found.k_gap == 1:
            # K-means cuts an even cloud into the same cells every time, so the groups are
            # stable without being real. The cap is that of `cluster.structure`.
            score = min(NO_GROUPS_CAP, score)
        return self.result(
            score=score,
            summary=f"With {k} groups the adjusted Rand index is {ari:.2f} on average: {reading}."
            + (
                " But the gap statistic found one group, and an even cloud is cut the same "
                "way every time, so this is no sign of real groups."
                if found.k_gap == 1 and ari >= 0.40
                else ""
            ),
            evidence={
                **result,
                "k_from": "gap" if found.k_gap > 1 else "silhouette",
                "capped_for_one_group": found.k_gap == 1,
                **matrix.evidence(),
            },
            recommendations=advice,
        )
