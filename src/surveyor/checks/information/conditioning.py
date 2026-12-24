"""info.conditioning: can a linear model tell the numeric features apart?"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy import linalg as scipy_linalg

from surveyor.checks._common import count, name_list
from surveyor.checks.information.spectrum import NO_MATRIX
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import product
from surveyor.core.registry import register_check
from surveyor.core.scoring import log_ramp
from surveyor.core.task import TaskType
from surveyor.information import famd as famd_module
from surveyor.information.famd import build_matrix

Floats = npt.NDArray[np.float64]

SINGULAR = 1e-12
"""Below this share of the largest singular value, the smallest one counts as zero."""
HIGH_VIF = 10.0
COEFFICIENT_FLOOR = 1e-8
MAX_LISTED = 20


def dependencies(block: Floats, names: list[str]) -> list[list[str]]:
    """Sets of columns where one is an exact linear combination of the others, found with a
    QR decomposition that picks the most independent columns first."""
    r, pivot = scipy_linalg.qr(block, mode="r", pivoting=True)
    r = r[: block.shape[1]]
    diagonal = np.abs(np.diag(r))
    rank = int((diagonal > SINGULAR * diagonal[0] * max(block.shape)).sum())
    sets = []
    for j in range(rank, block.shape[1]):
        weights = scipy_linalg.solve_triangular(r[:rank, :rank], r[:rank, j])
        used = np.flatnonzero(np.abs(weights) > COEFFICIENT_FLOOR)
        sets.append(sorted([names[pivot[j]], *(names[pivot[i]] for i in used)]))
    return sorted(sets)


@register_check
class Conditioning(Check):
    id = "info.conditioning"
    version = "1.0.0"
    investigate = ("collinearity-fixes",)
    category = "information"
    warns_only = True
    title = "Collinearity of the numeric features"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset()
    config_defaults = {"good_condition": 30.0, "bad_condition": 1000.0}  # noqa: RUF012
    explanation = Explanation(
        what="Measures how close the numeric features are to repeating each other exactly: the "
        "condition number of the standardised features, and for each feature how well the "
        "others predict it (the variance inflation factor, VIF).",
        why="When features nearly repeat each other, a linear model can't tell which one "
        "matters. Its coefficients swing with small changes in the data and can't be read.",
        bad_means="Some numeric features are almost, or exactly, combinations of others.",
        analogy="Two witnesses who always say the same thing: you can't tell which of them saw it.",
        learn_more=["condition-number-and-vif", "pca-and-svd"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        famd = build_matrix(ctx)
        if famd is None:
            return self.skip(NO_MATRIX)
        names = famd.numeric
        if len(names) < 2:
            return self.skip("needs at least two numeric feature columns")
        p = self.params(ctx)
        block = famd.numeric_block()
        singular = np.linalg.svd(block, compute_uv=False)
        exact = bool(singular[-1] < SINGULAR * singular[0])
        kappa = math.inf if exact else float(singular[0] / singular[-1])
        sets = dependencies(block, names) if exact else []
        dependent = {name for members in sets for name in members}

        correlation = product(block.T, block) / (famd.n - 1)
        vif = np.diag(np.linalg.pinv(correlation, hermitian=True)).copy()
        vif[[name in dependent for name in names]] = math.inf
        order = np.argsort(-vif, kind="stable")
        high: list[dict[str, Any]] = [
            {"feature": names[i], "vif": None if math.isinf(vif[i]) else float(vif[i])}
            for i in order
            if vif[i] > HIGH_VIF
        ]

        if exact:
            summary = (
                f"{count(len(dependent), 'numeric feature')} are exact combinations of each "
                f"other ({name_list(sorted(dependent))}), so a plain linear model has no single "
                "answer."
            )
        elif high:
            summary = (
                f"The numeric features nearly repeat each other (condition number "
                f"{kappa:,.0f}). {count(len(high), 'feature')} can be predicted well from the "
                f"others: {name_list([h['feature'] for h in high])}."
            )
        else:
            summary = (
                f"The numeric features can be told apart well (condition number {kappa:,.1f})."
            )
        score = 0.0 if exact else log_ramp(kappa, p["good_condition"], p["bad_condition"])
        advice = []
        if score < self._pass_at:
            advice.append(
                "Tree models are largely unaffected. For a linear model, drop or combine the "
                "listed features, or use regularisation (ridge or lasso)."
            )
        return self.result(
            score=score,
            # Repeated columns trouble a linear model and leave a tree model alone, so this
            # check warns and never fails (proposal 0035).
            severity=Severity.WARN if score < self._warn_at else None,
            summary=summary,
            evidence={
                "condition_number": kappa,
                "singular": exact,
                "n_numeric_features": len(names),
                "n_high_vif": len(high),
                "high_vif": high[:MAX_LISTED],
                "max_vif": None if exact else float(vif.max()),
                "dependency_sets": sets[:MAX_LISTED],
                "n_dependency_sets": len(sets),
                **famd_module.evidence(famd),
            },
            recommendations=advice,
        )
