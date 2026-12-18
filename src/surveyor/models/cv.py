"""Folds that respect the task, out-of-fold predictions and their metrics (SPEC-02 R-02.6)."""

from __future__ import annotations

import os
import warnings
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import Any, TypeVar

import numpy as np
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold
from threadpoolctl import threadpool_limits

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.models.prep import Floats, Ints, ModelData, model_data

T = TypeVar("T")

SIGNAL_MODEL = {"max_iter": 200, "learning_rate": 0.1, "early_stopping": False}
MANY_CLASSES = 5
MAX_TREES = 1000


def signal_model(n_classes: int) -> dict[str, Any]:
    """The settings of the quick model. It grows one tree per class in every round, so with many
    classes it gets fewer rounds: about 1,000 trees at most."""
    if n_classes <= MANY_CLASSES:
        return SIGNAL_MODEL
    return {**SIGNAL_MODEL, "max_iter": max(10, MAX_TREES // n_classes)}


MIN_ROWS = 30
_TINY = 1e-15


@dataclass(frozen=True)
class CVResult:
    predictions: Floats
    """Out-of-fold class probabilities (rows by classes) or predicted numbers."""
    baseline: Floats
    """The same from a model that ignores the features."""
    fold: Ints
    """The fold in which each row was held out."""
    fold_scores: list[float]
    """AUC or R² on each fold. NaN where a fold holds one class."""
    random_state: int

    def folds(self) -> list[tuple[Ints, Ints]]:
        """``(training rows, held-out rows)`` for each fold."""
        return [
            (np.flatnonzero(self.fold != k), np.flatnonzero(self.fold == k))
            for k in range(int(self.fold.max()) + 1)
        ]


def run_together(jobs: Sequence[Callable[[], T]]) -> list[T]:
    """Run jobs that fit models, several at a time, and return their results in order.

    Each model gets one thread, and there are as many models at once as processors. That is faster
    than one model on all threads, where the threads spend much of their time waiting for each
    other. The results are the same either way.
    """
    workers = min(len(jobs), os.cpu_count() or 1)
    if workers < 2:
        return [job() for job in jobs]
    with ThreadPoolExecutor(workers, initializer=_one_thread) as pool:
        return list(pool.map(lambda job: job(), jobs))


def _one_thread() -> None:
    # The limit belongs to the calling thread, so each worker sets its own. It ends with the worker.
    threadpool_limits(1)


def why_not(data: ModelData) -> str | None:
    """Why no model can be fitted, or None when one can."""
    if not data.names:
        return "needs a numeric or categorical feature"
    if len(data.y) < MIN_ROWS:
        return f"needs at least {MIN_ROWS} rows with a target"
    if len(np.unique(data.y)) < 2:
        return "needs a target with at least 2 values"
    if data.groups is not None and len(np.unique(data.groups)) < 2:
        return "needs at least 2 groups"
    return None


def signal_cv(ctx: SurveyContext) -> CVResult:
    """The cross-validated model of ``target.signal``, fitted once per survey."""

    def compute() -> CVResult:
        rng = ctx.rng_for("target.signal")
        data = model_data(ctx)
        return cross_validate(data, ctx.config.target.cv_folds, rng, signal_model(data.n_classes))

    return ctx.cache.get_or_compute(cache_keys.CV_PREDICTIONS, compute)


def cross_validate(
    data: ModelData, n_folds: int, rng: np.random.Generator, params: dict[str, Any]
) -> CVResult:
    random_state = int(rng.integers(2**31 - 1))
    fold = assign_folds(data, n_folds, random_state)
    shape = (len(data.y), data.n_classes) if data.labels is not None else (len(data.y),)
    predictions, baseline = np.zeros(shape), np.zeros(shape)
    result = CVResult(predictions, baseline, fold, [], random_state)
    folds = result.folds()
    fitted = run_together(
        [partial(fit_predict, data, train, test, random_state, params) for train, test in folds]
    )
    for (train, test), predicted in zip(folds, fitted, strict=True):
        predictions[test] = predicted
        baseline[test] = _ignore_features(data, train)
        result.fold_scores.append(score(data, test, predicted))
    return result


def assign_folds(data: ModelData, n_folds: int, random_state: int) -> Ints:
    """Stratified folds for classes, plain folds for numbers. Rows of one group stay together."""
    splitter: Any
    if data.groups is not None:
        n_folds = min(n_folds, len(np.unique(data.groups)))
        if data.labels is None:
            splitter = GroupKFold(n_folds)
        else:
            splitter = StratifiedGroupKFold(n_folds, shuffle=True, random_state=random_state)
    elif data.labels is not None and np.bincount(data.y.astype(np.int64)).max() >= n_folds:
        splitter = StratifiedKFold(n_folds, shuffle=True, random_state=random_state)
    else:
        splitter = KFold(n_folds, shuffle=True, random_state=random_state)
    fold = np.zeros(len(data.y), dtype=np.int64)
    with warnings.catch_warnings():
        # A class with fewer rows than folds is target.balance's business.
        warnings.simplefilter("ignore", UserWarning)
        splits = splitter.split(data.x, data.y, data.groups)
        held_out = [test for _, test in splits if len(test)]
    for k, test in enumerate(held_out):
        fold[test] = k
    return fold


def fit_predict(
    data: ModelData, train: Ints, test: Ints, random_state: int, params: dict[str, Any]
) -> Floats:
    """Fit on ``train``; return probabilities for every class, or numbers, for ``test``."""
    options = {
        "random_state": random_state,
        "categorical_features": data.categorical if data.categorical.any() else None,
        **params,
    }
    x, y, x_test = data.x[train], data.y[train], data.x[test]
    # scikit-learn 1.9 fails on a column that is empty in the training rows. A constant is as good.
    empty = np.isnan(x).all(axis=0)
    x[:, empty] = x_test[:, empty] = 0.0
    if data.labels is None:
        predicted: Floats = HistGradientBoostingRegressor(**options).fit(x, y).predict(x_test)
        return predicted
    out = np.zeros((len(test), data.n_classes))
    seen = np.unique(y).astype(np.int64)
    if len(seen) == 1:  # one class to learn from
        out[:, seen[0]] = 1.0
    else:
        model = HistGradientBoostingClassifier(**options).fit(x, y)
        out[:, model.classes_.astype(np.int64)] = model.predict_proba(x_test)
    return out


def _ignore_features(data: ModelData, train: Ints) -> Any:
    """What ``DummyClassifier("prior")`` or ``DummyRegressor("median")`` would predict."""
    if data.labels is None:
        return np.median(data.y[train])
    return np.bincount(data.y[train].astype(np.int64), minlength=data.n_classes) / len(train)


# ---------------------------------------------------------------- metrics


def score(data: ModelData, rows: Ints, predictions: Floats) -> float:
    """AUC for classes and R² for numbers."""
    y = data.y[rows]
    return r_squared(y, predictions) if data.labels is None else macro_auc(y, predictions)


def macro_auc(y: Floats, probabilities: Floats) -> float:
    """Mean one-against-the-rest ROC AUC over the classes. NaN if there is only one class."""
    n_classes = probabilities.shape[1]
    columns = [1] if n_classes == 2 else range(n_classes)
    areas = []
    for k in columns:
        mine = y == k
        n_mine, n_rest = int(mine.sum()), int((~mine).sum())
        if n_mine and n_rest:
            ranks = rankdata(probabilities[:, k])
            areas.append((ranks[mine].sum() - n_mine * (n_mine + 1) / 2) / (n_mine * n_rest))
    return float(np.mean(areas)) if areas else float("nan")


def balanced_accuracy(y: Floats, probabilities: Floats) -> float:
    """Mean share of each class that was recognised."""
    chosen = probabilities.argmax(axis=1)
    return float(np.mean([(chosen[y == k] == k).mean() for k in np.unique(y)]))


def log_loss(y: Floats, probabilities: Floats) -> float:
    clipped = np.clip(probabilities, _TINY, 1.0)
    mine = clipped[np.arange(len(y)), y.astype(np.int64)] / clipped.sum(axis=1)
    return float(-np.log(mine).mean())


def r_squared(y: Floats, predictions: Floats) -> float:
    spread = float(((y - y.mean()) ** 2).sum())
    if spread == 0:
        return float("nan")
    return 1.0 - float(((y - predictions) ** 2).sum()) / spread


def mean_and_std(scores: list[float]) -> tuple[float, float]:
    """Over the folds that have a score."""
    present = [s for s in scores if not np.isnan(s)]
    return (float(np.mean(present)), float(np.std(present))) if present else (float("nan"), 0.0)
