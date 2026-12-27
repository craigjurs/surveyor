"""info.target_information: how much of the target's uncertainty do the features remove?"""

from __future__ import annotations

import math

import numpy as np
import numpy.typing as npt
from scipy.optimize import minimize_scalar

from surveyor.checks._common import percent
from surveyor.core import cache_keys
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.models.cv import CVResult, signal_cv
from surveyor.models.prep import model_data

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.intp]

CLIP = 1e-6
TEMPERATURES = (0.25, 100.0)
"""The range in which the calibration looks for its one number."""


def tempered(probabilities: Floats, baseline: Floats, temperature: float) -> Floats:
    """Class probabilities moved towards the baseline (temperature above 1) or away from it:
    ``q ~ baseline * (p / baseline) ** (1 / T)``. 1 leaves them as they are, and a very large
    temperature gives the baseline, the prediction of a model that ignores the features."""
    p = np.clip(probabilities, CLIP, 1 - CLIP)
    b = np.clip(baseline, CLIP, 1 - CLIP)
    logits = np.log(b) + (np.log(p) - np.log(b)) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    q = np.exp(logits)
    out: Floats = q / q.sum(axis=1, keepdims=True)
    return out


def log_loss_bits(probabilities: Floats, codes: Ints) -> Floats:
    """The loss of each row in bits: minus the log of the probability of its true class."""
    true = np.clip(probabilities[np.arange(len(codes)), codes], CLIP, 1 - CLIP)
    loss: Floats = -np.log2(true)
    return loss


def calibrated_loss(cv: CVResult, codes: Ints) -> tuple[Floats, list[float]]:
    """The loss of each row after calibration, and the temperature of each fold.

    The temperature for the rows of one fold is the one that gives the lowest loss on the rows
    of the other folds. So no row's own label has a say in its predicted probabilities, and
    the loss stays an honest one.
    """
    loss = np.zeros(len(codes))
    temperatures = []
    low, high = (math.log(t) for t in TEMPERATURES)
    for k in range(int(cv.fold.max()) + 1):
        # The rows of the other folds that were themselves held out. With folds in time order
        # the earliest rows never were, and they have no prediction (SPEC-05 R-05.20).
        held, others = np.flatnonzero(cv.fold == k), np.flatnonzero((cv.fold >= 0) & (cv.fold != k))
        if not len(others):
            temperatures.append(1.0)
            loss[held] = log_loss_bits(cv.predictions[held], codes[held])
            continue

        def mean_loss(log_t: float, rows: Ints = others) -> float:
            q = tempered(cv.predictions[rows], cv.baseline[rows], math.exp(log_t))
            return float(log_loss_bits(q, codes[rows]).mean())

        found = minimize_scalar(mean_loss, bounds=(low, high), method="bounded")
        temperature = math.exp(float(found.x))
        temperatures.append(temperature)
        q = tempered(cv.predictions[held], cv.baseline[held], temperature)
        loss[held] = log_loss_bits(q, codes[held])
    return loss, temperatures


@register_check
class TargetInformation(Check):
    id = "info.target_information"
    version = "1.1.0"
    investigate = ("relevance-deep-dive",)
    category = "information"
    title = "Information about the target"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    config_defaults = {"good_fraction": 0.50, "bad_fraction": 0.05}  # noqa: RUF012
    explanation = Explanation(
        what="Measures, in bits, how much of the uncertainty about the target the features "
        "remove at the least. It uses the predictions that `target.signal` made on rows the "
        "model had not seen.",
        why="A model can't know more about the target than the features tell. What one quick "
        "model already gets out of them is a floor: the features hold at least that much.",
        bad_means="The features remove little of the uncertainty about the target, as far as "
        "a quick model can tell.",
        analogy="Twenty questions: each good answer halves what is left to guess. This counts "
        "how many of the needed questions the features answer.",
        learn_more=["cross-entropy-bound", "mutual-information", "cross-validation"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        if cache_keys.CV_PREDICTIONS not in ctx.cache:
            return self.skip("`target.signal` did not run, and this check uses its predictions")
        cv = signal_cv(ctx)  # the cached result of `target.signal`: nothing is fitted here
        data = model_data(ctx)
        p = self.params(ctx)
        held = cv.held_out  # every row, unless the folds ran forward in time
        if not len(held):
            return self.skip("no row was held out")
        if data.labels is not None:
            codes = data.y.astype(np.int64)
            shares = np.bincount(codes[held], minlength=data.n_classes) / len(held)
            shares = shares[shares > 0]
            h = float(-(shares * np.log2(shares)).sum())
            as_predicted = float(log_loss_bits(cv.predictions[held], codes[held]).mean())
            cross_entropy = as_predicted
            calibration: dict[str, object] = {"calibrated": False}
            if ctx.config.information.calibrate_predictions:
                loss, temperatures = calibrated_loss(cv, codes)
                cross_entropy = float(loss[held].mean())
                calibration = {
                    "calibrated": True,
                    "cross_entropy_as_predicted_bits": as_predicted,
                    "temperature": float(np.median(temperatures)),
                }
            lower = max(0.0, h - cross_entropy)
            fraction = lower / h if h > 0 else 0.0
            evidence = {
                "target_entropy_bits": h,
                "cross_entropy_bits": cross_entropy,
                "information_lower_bound_bits": lower,
                "fraction_explained": fraction,
                **calibration,
            }
            summary = (
                f"The features carry at least {lower:.2f} of the {h:.2f} bits of uncertainty "
                f"in the target ({percent(fraction)})."
            )
        else:
            variance = float(np.var(data.y[held]))
            mse = float(np.mean((data.y[held] - cv.predictions[held]) ** 2))
            if variance <= 0:
                return self.skip("the target has one value only")
            fraction = max(0.0, 1 - mse / variance)
            lower = max(0.0, 0.5 * math.log2(variance / mse)) if mse > 0 else math.inf
            evidence = {
                "target_variance": variance,
                "mse_out_of_fold": mse,
                "information_lower_bound_bits": lower,
                "fraction_explained": fraction,
            }
            summary = (
                f"The features explain at least {percent(fraction)} of the variation in the "
                f"target, which is {lower:.2f} bits of information about it."
            )
        advice = []
        score = ramp(fraction, p["good_fraction"], p["bad_fraction"])
        if score < self._pass_at:
            advice.append(
                "This is a floor from one quick model. If `info.relevance` finds few relevant "
                "features too, look for new features before you tune models."
            )
        return self.result(
            score=score,
            summary=summary,
            evidence={**evidence, "n_rows": len(held), "n_features": len(data.names)},
            recommendations=advice,
        )
