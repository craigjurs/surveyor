"""info.relevance: how much does each feature tell about the target on its own?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.information.mi import TOP, linfoot, relevance


@register_check
class RelevanceCheck(Check):
    id = "info.relevance"
    version = "1.0.0"
    investigate = ("relevance-deep-dive",)
    category = "information"
    title = "Relevance of each feature"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Estimates for each feature how much knowing it reduces the uncertainty about the "
        "target (mutual information), and tests each estimate against what shuffled targets "
        "give.",
        why="Features that say nothing about the target add cost and noise. Features that say "
        "a lot are where a model gets its skill, and worth a closer look.",
        bad_means="No single feature says much about the target. A model would have to find "
        "its signal in combinations of features, if there is any.",
        analogy="Asking each witness alone what they know about the case, before putting "
        "their stories together.",
        learn_more=["mutual-information"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        found = relevance(ctx)
        if found is None:
            return self.skip("no usable target, or no numeric or category feature column")
        config = ctx.config.information
        names = found.features.names
        n_features = len(names)
        n_relevant = int(found.relevant.sum())
        share = n_relevant / n_features
        rho = linfoot(found.mi)
        max_rho = float(rho.max())

        top: list[dict[str, Any]] = []
        for j in np.argsort(-found.mi, kind="stable")[:TOP]:
            low, high = found.intervals[int(j)]
            entry: dict[str, Any] = {
                "feature": names[j],
                "mi_nats": float(found.mi[j]),
                "information_coefficient": float(rho[j]),
                "mi_interval_90": [low, high],
                "relevant": bool(found.relevant[j]),
            }
            if found.target_entropy:
                entry["uncertainty_coefficient"] = float(found.mi[j] / found.target_entropy)
            top.append(entry)

        if n_relevant:
            summary = (
                f"{n_relevant} of {count(n_features, 'feature')} "
                f"{'says' if n_relevant == 1 else 'say'} something about the target on "
                f"{'its' if n_relevant == 1 else 'their'} own. The strongest is "
                f"{top[0]['feature']} (information coefficient {max_rho:.2f}, from 0 to 1)."
            )
        else:
            summary = (
                f"None of the {count(n_features, 'feature')} says something about the target "
                "on its own."
            )
        score = blend(
            [(ramp(max_rho, good=0.5, bad=0.1), 0.6), (ramp(share, good=0.3, bad=0.0), 0.4)]
        )
        advice = []
        if score < self._pass_at:
            advice.append(
                "This looks at one feature at a time. Features that only matter together score "
                "low here, so read it next to `target.signal`, which looks at all at once."
            )
        evidence: dict[str, Any] = {
            "n_features": n_features,
            "n_relevant": n_relevant,
            "relevant_share": share,
            "max_information_coefficient": max_rho,
            "top_features": top,
            "n_rows_used": len(found.y),
            "n_permutations": config.mi_permutations,
            "n_resamples": config.mi_bootstrap,
            "interval_method": found.resample,
            "unit": "nats",
        }
        if found.target_entropy is not None:
            evidence["target_entropy_nats"] = found.target_entropy
        if len(found.y) < len(ctx.data):
            evidence |= {"sampled": True, "sample_rows": len(found.y), "total_rows": len(ctx.data)}
        return self.result(score=score, summary=summary, evidence=evidence, recommendations=advice)
