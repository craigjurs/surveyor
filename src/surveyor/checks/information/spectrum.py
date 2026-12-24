"""info.spectrum: how many independent directions do the columns hold?"""

from __future__ import annotations

from surveyor.checks._common import count
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.information import famd as famd_module
from surveyor.information.famd import build_matrix

INFORMATION_TASKS = frozenset(
    {
        TaskType.ANY,
        TaskType.CLASSIFICATION,
        TaskType.REGRESSION,
        TaskType.CLUSTERING,
        TaskType.REPRESENTATION,
    }
)
NO_MATRIX = "no numeric or category feature column to look at"
ONE_COLUMN = "needs at least two numeric or category feature columns"
SHOWN_RATIOS = 50
MAY_FAIL = (TaskType.REPRESENTATION,)
"""For the other tasks, many columns that say the same thing is rarely fatal (SPEC-04 4.3)."""


@register_check
class Spectrum(Check):
    id = "info.spectrum"
    version = "1.0.0"
    investigate = ("redundancy-pruning",)
    category = "information"
    warns_only = True
    title = "Independent directions in the features"
    applies_to = INFORMATION_TASKS
    requires = frozenset()
    config_defaults = {"good_erank_ratio": 0.50, "bad_erank_ratio": 0.10}  # noqa: RUF012
    explanation = Explanation(
        what="Counts how many independent directions the feature columns hold together. Columns "
        "that rise and fall together count as one direction.",
        why="Fifty columns can hold far fewer than fifty ideas. The count of independent "
        "directions says how much there is to learn from, and how much is repeated.",
        bad_means="Most columns repeat what other columns already say.",
        analogy="An orchestra of 50 instruments where most play the same melody: many players, "
        "few parts.",
        learn_more=["pca-and-svd", "famd", "effective-rank"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        famd = build_matrix(ctx)
        if famd is None:
            return self.skip(NO_MATRIX)
        if famd.p_eff < 2:
            return self.skip(ONE_COLUMN)
        p = self.params(ctx)
        erank = famd.effective_rank(ctx.config.information.erank_from)
        ratio = erank / famd.p_eff
        score = ramp(ratio, p["good_erank_ratio"], p["bad_erank_ratio"])
        ratios = famd.ratios[:SHOWN_RATIOS]
        severity = None
        if score < self._warn_at and ctx.task.type not in MAY_FAIL:
            severity = Severity.WARN
        directions = max(1, round(erank))
        if directions >= famd.p_eff:
            # A category column fills several directions, so the count can pass the columns.
            summary = f"{count(famd.p_eff, 'column')}, and each brings something of its own."
        else:
            summary = (
                f"{count(famd.p_eff, 'column')} behave like about "
                f"{count(directions, 'independent direction')}."
            )
        advice = []
        if score < self._pass_at:
            advice.append(
                "Many columns repeat each other. See `info.redundancy` for the groups, and keep "
                "one column of each group for models that are sensitive to repeats."
            )
        return self.result(
            score=score,
            severity=severity,
            summary=summary,
            evidence={
                "effective_rank": erank,
                "effective_rank_of": ctx.config.information.erank_from,
                "participation_ratio": famd.participation_ratio,
                "k90": famd.k90,
                "p_eff": famd.p_eff,
                "erank_ratio": ratio,
                "explained_variance_ratios": ratios.tolist(),
                **famd_module.evidence(famd),
                "_figures": [
                    {
                        "title": "Share of the variance in each direction (scree plot)",
                        "kind": "bar" if len(ratios) <= 20 else "line",
                        "data": {
                            "x_label": "Direction, largest first",
                            "y_label": "Share of the variance",
                            "series": [
                                {
                                    "name": "Share of the variance",
                                    "x": list(range(1, len(ratios) + 1)),
                                    "y": ratios.tolist(),
                                }
                            ],
                        },
                    }
                ],
            },
            recommendations=advice,
        )
