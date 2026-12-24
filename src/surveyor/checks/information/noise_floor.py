"""info.noise_floor: how many directions carry structure beyond noise?"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt
from sklearn.utils.extmath import randomized_svd

from surveyor.checks._common import count, percent
from surveyor.checks.information.spectrum import INFORMATION_TASKS, NO_MATRIX, ONE_COLUMN
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.information import famd as famd_module
from surveyor.information.famd import Famd, build_matrix
from surveyor.information.mi import shuffle_threshold
from surveyor.models.cv import run_together

Floats = npt.NDArray[np.float64]

MAX_EIGENVALUES = 50
TIE = 1e-9
"""How far above its threshold an eigenvalue must lie, as a share of the threshold."""
SCORED_TASKS = (TaskType.CLUSTERING, TaskType.REPRESENTATION)


def top_eigenvalues(z: Floats, m: int, truncated: bool, seed: int) -> Floats:
    """The ``m`` largest eigenvalues of the covariance of ``z``."""
    if truncated:
        singular = randomized_svd(z, n_components=m, random_state=seed)[1]
    else:
        singular = np.linalg.svd(z, compute_uv=False)[:m]
    values: Floats = np.asarray(singular, dtype=np.float64) ** 2 / (len(z) - 1)
    return values


def shuffled(famd: Famd, seed: int) -> Floats:
    """The matrix with the rows of every original column in a new order of its own, so that no
    column has anything to do with another. The columns of one category column move together."""
    rng = np.random.default_rng(seed)
    out = np.empty_like(famd.z)
    for index in famd.groups.values():
        order = rng.permutation(famd.n)
        out[:, index] = famd.z[order[:, None], index]
    return out


@register_check
class NoiseFloor(Check):
    id = "info.noise_floor"
    version = "1.0.0"
    investigate = ("structure-check",)
    category = "information"
    title = "Structure beyond noise"
    applies_to = INFORMATION_TASKS
    requires = frozenset()
    explanation = Explanation(
        what="Compares the directions in the data with what the same columns give after each "
        "is shuffled on its own, so that they share nothing. Directions that stand above the "
        "shuffled ones carry structure that the columns share.",
        why="Any table of numbers has some largest direction, even pure noise. To find groups "
        "or to compress the data, the columns must share structure that noise alone would not "
        "give.",
        bad_means="The columns share no structure: each one varies on its own.",
        analogy="Listening for a tune in the hiss of a radio: you first need to know how loud "
        "hiss alone can be.",
        learn_more=["parallel-analysis", "marchenko-pastur", "pca-and-svd"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        famd = build_matrix(ctx)
        if famd is None:
            return self.skip(NO_MATRIX)
        if famd.p_eff < 2:
            return self.skip(ONE_COLUMN)
        n, p = famd.z.shape
        m = min(MAX_EIGENVALUES, p, len(famd.singular))
        observed = famd.eigenvalues[:m]

        rng = ctx.rng_for(self.id)
        reps = ctx.config.information.parallel_analysis_reps
        seeds = [int(rng.integers(0, 2**31 - 1)) for _ in range(reps)]
        permuted = np.array(
            run_together(
                [
                    lambda seed=seed: top_eigenvalues(shuffled(famd, seed), m, famd.truncated, seed)
                    for seed in seeds
                ]
            )
        )
        threshold = shuffle_threshold(np.asarray(permuted))
        # A direction that shuffling leaves as it is equals its threshold up to rounding.
        below = np.flatnonzero(observed <= threshold * (1 + TIE))
        k_signal = int(below[0]) if len(below) else m
        signal_share = float(observed[:k_signal].sum() / famd.total_variance)

        # Marchenko-Pastur: with independent columns of equal variance, no eigenvalue of the
        # covariance lies far above (1 + sqrt(p / n))^2 times that variance.
        sigma2 = famd.total_variance / p
        edge = (1 + math.sqrt(p / n)) ** 2
        k_mp = int((famd.eigenvalues / sigma2 > edge).sum())

        evidence = {
            "k_signal": k_signal,
            "signal_share": signal_share,
            "k_marchenko_pastur": k_mp,
            "marchenko_pastur_edge": edge,
            "marchenko_pastur_note": "assumes independent entries without heavy tails; a "
            "cross-check, not the count that is scored",
            "n_permutations": reps,
            "eigenvalues": observed.tolist(),
            "permutation_thresholds": threshold.tolist(),
            "n_eigenvalues_tested": m,
            **famd_module.evidence(famd),
        }
        if k_signal == 0:
            summary = "No shared structure beyond noise: every column varies on its own."
        else:
            summary = (
                f"{count(k_signal, 'direction')} "
                f"{'carries' if k_signal == 1 else 'carry'} structure beyond noise, with "
                f"{percent(signal_share)} of the variance."
            )
            if k_signal == m and m < p:
                summary += f" Only the first {m} were tested."
        if ctx.task.type not in SCORED_TASKS:
            # Features need not share structure to predict a target (SPEC-04 4.3).
            return self.info(summary=summary, evidence=evidence)
        score = blend(
            [(ramp(k_signal, good=2, bad=0), 0.5), (ramp(signal_share, good=0.5, bad=0.1), 0.5)]
        )
        return self.result(
            score=score,
            severity=Severity.FAIL if k_signal == 0 else None,
            summary=summary,
            evidence=evidence,
            recommendations=[]
            if score >= self._pass_at
            else [
                "With little shared structure, groups or a compact representation are unlikely. "
                "Look for columns that describe the same things from different sides."
            ],
        )
