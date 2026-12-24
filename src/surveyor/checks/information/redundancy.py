"""info.redundancy: which features say the same thing?"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from surveyor.checks._common import count, name_list, percent, sample_note
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.information.mi import (
    Features,
    discrete_mi,
    encode_features,
    entropy,
    estimate,
    linfoot,
    relevance,
)
from surveyor.models.cv import run_together

Floats = npt.NDArray[np.float64]

MAX_FEATURES = 50
ROWS = 5000
MRMR_LENGTH = 20
MAX_LISTED = 20
STRONGEST_PAIRS = 10


def spread(features: Features) -> Floats:
    """How spread out each column is, on a scale that doesn't depend on its unit: the variance
    of a numeric column after scaling to the range 0 to 1, and for a category column the chance
    that two rows differ, on the same scale (at most 0.25)."""
    out = np.zeros(features.x.shape[1])
    for j in range(features.x.shape[1]):
        values = features.x[:, j]
        if features.discrete[j]:
            _, counts = np.unique(values, return_counts=True)
            out[j] = (1 - ((counts / counts.sum()) ** 2).sum()) / 4
        else:
            low, high = values.min(), values.max()
            out[j] = ((values - low) / (high - low)).var() if high > low else 0.0
    return out


def pairwise_mi(x: Floats, discrete: npt.NDArray[np.bool_], seed: int) -> Floats:
    """Mutual information of every pair of columns, in nats.

    Two continuous columns and a continuous with a discrete column use the nearest-neighbour
    estimators. Two discrete columns use their table of counts.
    """
    p = x.shape[1]
    out = np.zeros((p, p))
    continuous = np.flatnonzero(~discrete)
    categories = np.flatnonzero(discrete)

    def against_earlier(place: int) -> tuple[int, Floats]:
        target = continuous[place]
        others = continuous[:place]
        found = estimate(
            x[:, others], np.zeros(len(others), dtype=bool), x[:, target], False, seed, others
        )
        return target, found

    def against_continuous(column: int) -> tuple[int, Floats]:
        found = estimate(
            x[:, continuous], np.zeros(len(continuous), dtype=bool), x[:, column], True, seed,
            continuous,
        )  # fmt: skip
        return column, found

    jobs = [lambda i=i: against_earlier(i) for i in range(1, len(continuous))]
    for target, values in run_together(jobs):
        earlier = continuous[: int(np.flatnonzero(continuous == target)[0])]
        out[target, earlier] = out[earlier, target] = values
    if len(continuous):
        usable = [c for c in categories if len(np.unique(x[:, c])) > 1]
        for column, values in run_together([lambda c=c: against_continuous(c) for c in usable]):
            out[column, continuous] = out[continuous, column] = values
    for i, a in enumerate(categories):
        for b in categories[:i]:
            out[a, b] = out[b, a] = discrete_mi(x[:, a], x[:, b])
    return out


def strengths(mi: Floats, x: Floats, discrete: npt.NDArray[np.bool_], how: str) -> Floats:
    """Each pair's mutual information as a strength from 0 to 1.

    For two continuous columns: Linfoot's coefficient. With a discrete column the mutual
    information can't be larger than the entropy of that column, so the strength is its share of
    that entropy (of the smaller one, for two discrete columns). Linfoot's coefficient of a
    perfect copy of a yes/no column is 0.87 at most, below the threshold (proposal 0031).
    """
    out = np.asarray(linfoot(mi), dtype=np.float64)
    if how != "share_of_entropy":
        return out
    entropies = np.array([entropy(x[:, j]) if discrete[j] else np.inf for j in range(x.shape[1])])
    limit = np.minimum.outer(entropies, entropies)
    capped = np.isfinite(limit)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(limit > 0, mi / limit, 0.0)
    out[capped] = np.clip(share[capped], 0.0, 1.0)
    return out


def mrmr(relevance_mi: Floats, pair_mi: Floats, length: int) -> list[int]:
    """Minimum redundancy, maximum relevance (Peng et al. 2005): pick the feature that tells most
    about the target, then again and again the one with the best balance of telling about the
    target and not repeating those already picked."""
    chosen = [int(np.argmax(relevance_mi))]
    left = [j for j in range(len(relevance_mi)) if j != chosen[0]]
    while left and len(chosen) < length:
        gain = [relevance_mi[j] - pair_mi[j, chosen].mean() for j in left]
        best = left[int(np.argmax(gain))]
        chosen.append(best)
        left.remove(best)
    return chosen


@register_check
class Redundancy(Check):
    id = "info.redundancy"
    version = "1.0.0"
    investigate = ("redundancy-pruning",)
    category = "information"
    warns_only = True
    title = "Features that repeat each other"
    applies_to = frozenset(
        {
            TaskType.CLASSIFICATION,
            TaskType.REGRESSION,
            TaskType.CLUSTERING,
            TaskType.REPRESENTATION,
        }
    )
    requires = frozenset()
    config_defaults = {"good_share": 0.10, "bad_share": 0.60}  # noqa: RUF012
    explanation = Explanation(
        what="Measures for each pair of features how much one tells about the other, with a "
        "measure that sees relations of any shape, and groups the features that nearly "
        "determine each other.",
        why="A group of features that repeat each other counts as one source of information. "
        "Keeping all of them costs time, hides which one matters, and gives that source more "
        "say in some models.",
        bad_means="A large share of the features sits in groups that repeat each other.",
        analogy="The same news story from five newspapers that all copied one agency: five "
        "clippings, one source.",
        learn_more=["mutual-information", "mrmr"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        config = ctx.config.information
        frame = ctx.sample(ROWS, "redundancy")
        features = encode_features(ctx, frame)
        if features.x.shape[1] < 2 or len(frame) < 50:
            return self.skip("needs at least two numeric or category feature columns")

        found = relevance(ctx)
        if found is not None and found.features.names == features.names:
            rank, ranked_by = found.mi, "relevance"
        else:
            rank, ranked_by = spread(features), "spread"
        keep = np.sort(np.argsort(-rank, kind="stable")[:MAX_FEATURES])
        x, discrete = features.x[:, keep], features.discrete[keep]
        names = [features.names[j] for j in keep]

        seed = int(ctx.rng_for(self.id).integers(0, 2**31 - 1))
        mi = pairwise_mi(x, discrete, seed)
        strength = strengths(mi, x, discrete, config.discrete_strength)
        linked = np.triu(strength > config.redundancy_threshold, k=1)
        _, labels = connected_components(csr_matrix(linked), directed=False)
        sizes = np.bincount(labels)
        groups = sorted(
            ([names[j] for j in np.flatnonzero(labels == g)] for g in np.flatnonzero(sizes >= 2)),
            key=lambda members: (-len(members), members),
        )
        n_grouped = int(sizes[sizes >= 2].sum())
        share = n_grouped / len(names)

        upper = np.triu_indices(len(names), k=1)
        order = np.argsort(-strength[upper], kind="stable")[:STRONGEST_PAIRS]
        pairs = [
            {
                "features": [names[upper[0][i]], names[upper[1][i]]],
                "strength": float(strength[upper][i]),
                "mi_nats": float(mi[upper][i]),
            }
            for i in order
        ]
        evidence: dict[str, Any] = {
            "n_features": len(names),
            "n_candidate_features": features.x.shape[1],
            "selected_by": ranked_by,
            "threshold": config.redundancy_threshold,
            "n_groups": len(groups),
            "n_features_in_groups": n_grouped,
            "share_in_groups": share,
            "groups": [members[:MAX_LISTED] for members in groups[:MAX_LISTED]],
            "strongest_pairs": pairs,
            "strength_of_discrete_pairs": config.discrete_strength,
            **sample_note(ctx, frame),
        }
        if ranked_by == "relevance":
            picked = mrmr(rank[keep], mi, MRMR_LENGTH)
            evidence["mrmr_ranking"] = [names[j] for j in picked]

        if groups:
            largest = groups[0]
            summary = (
                f"{n_grouped} of {count(len(names), 'feature')} ({percent(share)}) repeat "
                f"another feature, in {count(len(groups), 'group')}. The largest group: "
                f"{name_list(largest)}."
            )
        else:
            summary = f"None of the {count(len(names), 'feature')} repeats another one."
        p = self.params(ctx)
        score = ramp(share, p["good_share"], p["bad_share"])
        advice = []
        if groups:
            advice.append(
                "From each group keep the feature that is easiest to get and to explain. "
                + (
                    "The `mrmr_ranking` in the evidence lists features that tell about the "
                    "target without repeating each other."
                    if ranked_by == "relevance"
                    else "Dropping the others loses little."
                )
            )
        return self.result(
            score=score,
            severity=Severity.WARN if score < self._warn_at else None,
            summary=summary,
            evidence=evidence,
            recommendations=advice,
        )
