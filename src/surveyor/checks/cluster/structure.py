"""cluster.structure: how many groups are there, and how well apart?"""

from __future__ import annotations

from typing import Any

from surveyor.checks.cluster._shared import NO_MATRIX, TASKS, build, structure
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp

NO_GROUPS_CAP = 0.4


@register_check
class ClusterStructure(Check):
    id = "cluster.structure"
    version = "1.0.0"
    investigate = ("cluster-validity",)
    category = "information"
    title = "Number and separation of groups"
    applies_to = TASKS
    requires = frozenset()
    explanation = Explanation(
        what="Splits the rows into 1, 2, 3 and more groups with k-means and asks three "
        "methods which number fits. The gap statistic compares with evenly spread points and "
        "can answer 'one group'. The silhouette measures how much closer rows are to their "
        "own group than to the next. BIC fits bell-shaped groups.",
        why="The number of groups is the first thing a clustering project has to settle, and "
        "no single method is right every time. When three agree you can trust the number.",
        bad_means="The groups overlap, or the best answer is one group: the data has no "
        "clear segments.",
        analogy="Sorting laundry into piles. Whites and colours make two clear piles. "
        "Sorting a heap of greys by shade gives as many piles as you care to make.",
        learn_more=["gap-statistic", "silhouette"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        matrix = build(ctx)
        if matrix is None:
            return self.skip(NO_MATRIX)
        found = structure(ctx, matrix)
        if found is None:
            return self.skip("needs at least 3 distinct rows")
        s = ramp(found.best_silhouette, good=0.50, bad=0.15)
        score = min(NO_GROUPS_CAP, s) if found.k_gap == 1 else s
        answers = [found.k_gap, found.k_silhouette, found.k_bic]
        most = max(answers.count(k) for k in answers)
        confidence = {3: 1.0, 2: 0.75}.get(most, 0.5)
        if most == 3:
            agreement = f"All three methods say {found.k_gap}."
        else:
            bic = "no answer" if found.k_bic is None else str(found.k_bic)
            agreement = (
                f"The methods differ: gap statistic {found.k_gap}, silhouette "
                f"{found.k_silhouette}, BIC {bic}."
            )
        if found.k_gap == 1:
            summary = (
                "The gap statistic finds one group: no more structure than evenly spread "
                f"points. The best split into more, {found.k_silhouette} groups, has a "
                f"silhouette of {found.best_silhouette:.2f}. {agreement}"
            )
        else:
            summary = (
                f"{found.k_gap} groups by the gap statistic. Best silhouette "
                f"{found.best_silhouette:.2f} at {found.k_silhouette} groups. {agreement}"
            )
        advice = []
        if found.k_gap == 1:
            advice.append(
                "Treat any segments as a convenience, not as a finding: the data does not "
                "fall into groups by itself."
            )
        elif most < 3:
            advice.append(
                "Look at the groups for each of the numbers named, and keep the one that "
                "people who know the subject can describe in words."
            )
        table = found.table()
        evidence: dict[str, Any] = {
            "k_gap": found.k_gap,
            "k_silhouette": found.k_silhouette,
            "k_bic": found.k_bic,
            "best_silhouette": found.best_silhouette,
            "methods_agreeing": most,
            "n_reference_sets": found.n_reference_sets,
            "per_k": table,
            **matrix.evidence(),
            "_figures": [
                {
                    "title": "Gap statistic by number of groups",
                    "kind": "line",
                    "data": {
                        "x_label": "Number of groups",
                        "y_label": "Gap",
                        "series": [
                            {
                                "name": "Gap",
                                "x": [row["k"] for row in table],
                                "y": [row["gap"] for row in table],
                            }
                        ],
                    },
                }
            ],
        }
        return self.result(
            score=score,
            confidence=confidence,
            summary=summary,
            evidence=evidence,
            recommendations=advice,
        )
