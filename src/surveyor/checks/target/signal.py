"""target.signal: do the features say anything about the target?"""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import sample_note
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.models.cv import (
    balanced_accuracy,
    log_loss,
    macro_auc,
    mean_and_std,
    r_squared,
    signal_cv,
    why_not,
)
from surveyor.models.prep import model_data


@register_check
class Signal(Check):
    id = "target.signal"
    version = "2.1.0"
    investigate = ("signal-diagnosis",)
    category = "target"
    title = "Learnable signal"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    explanation = Explanation(
        what="Trains one quick model, tests it on rows it hasn't seen, and compares it with a "
        "guess that ignores the features. It measures whether there is a pattern to learn, not "
        "how good a tuned model would be.",
        why="If a decent general model finds nothing, a better model rarely will. Better features "
        "would.",
        bad_means="The features in this dataset say little about the target.",
        analogy="Before you dig a well, you push a rod into the ground to see if it comes up wet.",
        learn_more=["cross-validation", "roc-auc", "r-squared"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        data = model_data(ctx)
        reason = why_not(data)
        if reason:
            return self.skip(reason)
        cv = signal_cv(ctx)
        _, fold_std = mean_and_std(cv.fold_scores)
        evidence: dict[str, Any] = {
            "n_rows": len(data.y),
            "n_features": len(data.names),
            "n_folds": len(cv.fold_scores),
        }
        # With folds in time order the earliest rows are never held out (SPEC-05 R-05.20).
        rows = cv.held_out
        y, predicted, baseline = data.y[rows], cv.predictions[rows], cv.baseline[rows]
        if cv.forward:
            evidence |= {"cv_scheme": "forward_chaining", "cv_gap": cv.gap, "n_held_out": len(y)}
        if data.labels is not None:
            auc = macro_auc(y, predicted)
            if not np.isfinite(auc):
                return self.skip("the rows that were held out have one class only")
            loss, guess = log_loss(y, predicted), log_loss(y, baseline)
            score, worse = ramp(auc, 0.85, 0.55), loss > guess
            evidence |= {
                "auc": auc,
                "auc_fold_std": fold_std,
                "balanced_accuracy": balanced_accuracy(y, predicted),
                "log_loss": loss,
                "log_loss_baseline": guess,
            }
            summary = f"A quick model reaches AUC {auc:.2f}, where 0.50 is guessing"
            worse_text = "its probabilities are worse than always giving the class shares"
        else:
            r2 = r_squared(y, predicted)
            if not np.isfinite(r2):
                return self.skip("the rows that were held out have one target value only")
            mae = float(np.abs(y - predicted).mean())
            guess = float(np.abs(y - baseline).mean())
            relative = mae / guess if guess else float("inf")
            score, worse = ramp(r2, 0.60, 0.0), relative > 1
            evidence |= {
                "r2": r2,
                "r2_fold_std": fold_std,
                "mae": mae,
                "mae_baseline": guess,
                "relative_mae": relative,
            }
            summary = f"A quick model explains {max(r2, 0.0):.0%} of the variation in the target"
            worse_text = "its errors are larger than always guessing the median"
        evidence |= sample_note(ctx, ctx.data.iloc[data.rows])
        advice = []
        if worse or score < 0.8:
            advice.append(
                "Look for features that are closer to the cause of the outcome before you tune "
                "models."
            )
        return self.result(
            score=score,
            severity=Severity.FAIL if worse else None,
            confidence=blend(
                [(1 - min(1.0, fold_std / 0.1), 0.5), (ramp(len(data.y), 5000, 200), 0.5)]
            ),
            summary=(f"{summary}, but {worse_text}." if worse else f"{summary}.")
            + (" Each model was tested on rows later than those it learned from." * cv.forward),
            evidence=evidence,
            recommendations=advice,
        )
