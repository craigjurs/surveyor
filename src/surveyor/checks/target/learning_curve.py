"""target.learning_curve: would more rows help?"""

from __future__ import annotations

from functools import partial

import numpy as np

from surveyor.checks._common import sample_note
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.models.cv import (
    fit_predict,
    mean_and_std,
    run_together,
    score,
    signal_cv,
    signal_model,
    why_not,
)
from surveyor.models.prep import model_data

FRACTIONS = (0.1, 0.25, 0.5, 0.75, 1.0)
MIN_ROWS = 200
CLEAR_GAIN = 0.02
"""A gain per doubling above this is put to the reader as worth having."""


@register_check
class LearningCurve(Check):
    id = "target.learning_curve"
    version = "2.2.0"
    investigate = ("more-data-estimate",)
    category = "target"
    title = "Learning curve"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Trains the same quick model on 10%, 25%, 50%, 75% and 100% of the rows and watches "
        "how its score grows.",
        why="If the score is still climbing at the end, more rows will probably make the model "
        "better. If it's flat, they probably won't.",
        bad_means="The model is still hungry for data. A flat curve is good news about the number "
        "of rows only: look at the signal check to see how high it is.",
        analogy="When you learn a language, the first hundred words change everything. The "
        "ten-thousandth hardly matters.",
        learn_more=["learning-curves", "cross-validation"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        data = model_data(ctx)
        reason = why_not(data)
        if reason is None and len(data.y) < MIN_ROWS:
            reason = f"needs at least {MIN_ROWS} rows with a target"
        if reason:
            return self.skip(reason)
        cv = signal_cv(ctx)
        rng = ctx.rng_for(self.id)
        scores: dict[float, list[float]] = {f: [] for f in FRACTIONS}
        jobs = []
        for (train, test), full in zip(cv.folds(), cv.fold_scores, strict=True):
            order = rng.permutation(train)  # each smaller set is part of the next one
            for fraction in FRACTIONS[:-1]:
                part = np.sort(order[: max(2, round(fraction * len(train)))])
                jobs.append((fraction, part, test))
            scores[1.0].append(full)
        model = signal_model(data.n_classes)
        fitted = run_together(
            [
                partial(fit_predict, data, part, test, cv.random_state, model)
                for _, part, test in jobs
            ]
        )
        for (fraction, _, test), predicted in zip(jobs, fitted, strict=True):
            scores[fraction].append(score(data, test, predicted))
        points = []
        for fraction, values in scores.items():
            mean, std = mean_and_std(values)
            points.append({"fraction": fraction, "mean": mean, "std": std})
        slope = points[-1]["mean"] - points[FRACTIONS.index(0.5)]["mean"]
        if not np.isfinite(slope):
            return self.skip("needs more than one class in each fold")
        metric = "R²" if data.labels is None else "AUC"
        if slope > CLEAR_GAIN:
            summary = f"{metric} still rises by {slope:.3f} when the rows double: more data likely "
            summary += "helps."
        else:
            summary = f"{metric} has nearly levelled off at {points[-1]['mean']:.2f}: more rows of "
            summary += "the same kind will probably change little."
        recommendations = ["Collect more rows if you can."] if slope > CLEAR_GAIN else []
        result = self.result(score=ramp(slope, 0.005, 0.05), summary=summary, evidence={})
        if ctx.source_sampled and ctx.total_rows is not None and result.severity.value != "pass":
            # The curve is of the rows that were loaded. The table has more (SPEC-09 4.6.4).
            summary += f" This was measured on a sample of {len(ctx.data)} rows. The table has "
            summary += f"{ctx.total_rows}."
            recommendations.insert(
                0,
                "Raise `connectors.max_load_rows` and survey again before you collect more data.",
            )
        return self.result(
            score=ramp(slope, 0.005, 0.05),
            summary=summary,
            evidence={
                "metric": "r2" if data.labels is None else "auc",
                "tail_slope": slope,
                "points": points,
                "_figures": [
                    {
                        "title": "Score by share of the training rows",
                        "kind": "line",
                        "data": {
                            "x_label": "Share of the training rows",
                            "y_label": metric,
                            "series": [
                                {
                                    "name": metric,
                                    "x": [p["fraction"] for p in points],
                                    "y": [p["mean"] for p in points],
                                }
                            ],
                        },
                    }
                ],
                **sample_note(ctx, ctx.data.iloc[data.rows]),
            },
            recommendations=recommendations,
        )
