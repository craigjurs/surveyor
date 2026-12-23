"""coverage.discrepancy: one number for how evenly the data fills its space."""

from __future__ import annotations

import numpy as np
from scipy.stats import qmc

from surveyor.checks.coverage.holes import COVERAGE_TASKS, NO_SPACE
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import log_ramp, severity_from_score
from surveyor.core.severity import Severity
from surveyor.coverage import geometry
from surveyor.coverage.space import build_space

SAMPLE_ROWS = 2_000
SOBOL_POWER = 11
N_UNIFORM = 20
CONFIDENCE = 0.5
NOTE = (
    "Low discrepancy means even coverage; real data is rarely even, so read this with "
    "coverage.holes."
)


@register_check
class Discrepancy(Check):
    id = "coverage.discrepancy"
    version = "1.0.0"
    investigate = ("density-review",)
    category = "coverage"
    title = "Evenness of coverage"
    applies_to = COVERAGE_TASKS
    requires = frozenset({"numeric>=2"})
    config_defaults = {"good_ratio": 2.0, "bad_ratio": 50.0}  # noqa: RUF012
    explanation = Explanation(
        what="Measures how unevenly the rows fill the full range of the features, and compares "
        "that with rows placed at random.",
        why="It is a quick summary of coverage in one number. Very uneven data leaves much of "
        "the range of the features without rows.",
        bad_means="The rows fill the range of the features far less evenly than random points "
        "would. That is often legitimate, so this check never fails on its own.",
        analogy="Seats taken in a cinema: the same number of people can sit spread through the "
        "hall or all in the front rows.",
        learn_more=["discrepancy", "sobol-sequences"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        space = build_space(ctx)
        if space is None:
            return self.skip(NO_SPACE)
        p = self.params(ctx)
        rng = ctx.rng_for(self.id)
        n = min(len(space.u), SAMPLE_ROWS)
        rows = np.sort(rng.choice(len(space.u), size=n, replace=False))
        d_data = float(qmc.discrepancy(space.u[rows], method="CD"))
        d_unif = float(
            np.median(
                [qmc.discrepancy(rng.random((n, space.d)), method="CD") for _ in range(N_UNIFORM)]
            )
        )
        d_sobol = float(qmc.discrepancy(geometry.sobol(space.d, SOBOL_POWER, rng)[:n], method="CD"))
        ratio = d_data / d_unif
        score = log_ramp(ratio, p["good_ratio"], p["bad_ratio"])
        severity = severity_from_score(score, self._pass_at, self._warn_at)
        return self.result(
            score=score,
            severity=Severity.WARN if severity is Severity.FAIL else severity,
            confidence=CONFIDENCE,
            summary=f"The rows fill the range of the features {ratio:,.3g} times less evenly "
            "than random points would.",
            evidence={
                "D_data": d_data,
                "D_unif": d_unif,
                "D_sobol": d_sobol,
                "ratio": ratio,
                "discrepancy_rows": n,
                "note": NOTE,
                **space.evidence(),
            },
        )
