"""target.leakage: can one feature alone predict the target almost perfectly?"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from functools import partial
from typing import Any, ClassVar

import numpy as np
from scipy.stats import rankdata
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression

from surveyor.checks._common import count, name_list, sample_note
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import JSONValue
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.models.cv import MIN_ROWS, fit_predict, make_splits, run_together, score, why_not
from surveyor.models.prep import Floats, ModelData, model_data, rank_code

SMALL_MODEL = {"max_depth": 3, "max_iter": 50}
FOLDS = 3
SCREEN_ROWS = 10_000
SHOWN = 10


@register_check
class Leakage(Check):
    id = "target.leakage"
    version = "2.2.0"
    investigate = ("leakage-forensics",)
    category = "target"
    title = "Target leakage"
    applies_to = frozenset({TaskType.CLASSIFICATION, TaskType.REGRESSION})
    requires = frozenset({"target"})
    blocking = True
    config_defaults: ClassVar[Mapping[str, JSONValue]] = {
        "leak_auc": 0.99,
        "leak_r2": 0.98,
        "suspect_auc": 0.95,
        "suspect_r2": 0.90,
        "max_features": 200,
    }
    explanation = Explanation(
        what="Fits a small model on each feature alone and checks whether one of them predicts "
        "the target almost perfectly.",
        why="Real features are rarely that good. One that is may be a copy of the target, or may "
        "be filled in after the outcome is known. It won't be there when you need a prediction.",
        bad_means="A model would score very well in testing and then fail in use. A suspect "
        "isn't proof: some features are simply strong, so check when each one is recorded. Once "
        "you know a feature is fine, name it in checked_columns and it stops counting.",
        analogy="It's like an exam where the answers are printed on the back. Everyone passes, "
        "and nobody has learned anything.",
        learn_more=["leakage", "roc-auc", "r-squared"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        data = _with_identifiers(ctx, model_data(ctx))
        reason = why_not(data)
        if reason:
            return self.skip(reason)
        params = self.params(ctx)
        rng = ctx.rng_for(self.id)
        random_state = int(rng.integers(2**31 - 1))
        identifiers = set(ctx.columns_of(ColumnType.IDENTIFIER))
        tested = _screen(data, identifiers, int(params["max_features"]), rng, random_state)
        splits, gap = make_splits(data, FOLDS, random_state, ctx.task.horizon or 0)

        kind = "r2" if data.labels is None else "auc"
        leak_at, suspect_at = float(params[f"leak_{kind}"]), float(params[f"suspect_{kind}"])
        found: list[dict[str, Any]] = []
        alone = run_together(
            [partial(single_feature_score, data.columns([i]), splits, random_state) for i in tested]
        )
        by_rank: set[str] = set()
        checked = set(ctx.config.target.checked_columns)
        for i, value in zip(tested, alone, strict=True):
            name, flag = data.names[i], None
            if data.labels is None and not data.categorical[i]:
                ranked = rank_agreement(data.x[:, i], data.y)
                if ranked > value:
                    value = ranked
                    by_rank.add(name)
            if name in identifiers:
                flag = "id_signal" if value >= suspect_at else None
            elif value >= suspect_at:
                flag = "leak" if value >= leak_at else "suspect"
            if flag in ("suspect", "id_signal") and name in checked:
                flag = "checked"  # the user has looked at it and vouches for it
            measure = "rank" if name in by_rank else kind
            found.append({"feature": name, "metric": value, "measure": measure, "flag": flag})
        found.sort(key=lambda f: -f["metric"])

        flagged = {f: [x["feature"] for x in found if x["flag"] == f] for f in _FLAGS}
        leaks, others = flagged["leak"], flagged["suspect"] + flagged["id_signal"]
        points = 0.0 if leaks else ramp(len(others), 0, 3)
        severity = Severity.FAIL if leaks else Severity.WARN if others else Severity.PASS
        metric = "R²" if data.labels is None else "AUC"
        if found[0]["measure"] == "rank":
            best = f"The best single feature, {found[0]['feature']}, has a squared rank "
            best += "correlation of "
        else:
            best = f"The best single feature, {found[0]['feature']}, reaches {metric} "
        return self.result(
            score=points,
            severity=severity,
            blocking=bool(leaks),
            summary=(
                f"{name_list(leaks)} {'gives' if len(leaks) == 1 else 'give'} the target away. "
                if leaks
                else f"{count(len(others), 'feature')} to check. "
                if others
                else "No single feature gives the target away. "
            )
            + f"{best}{found[0]['metric']:.3f}."
            + (
                f" You marked {name_list(flagged['checked'])} as checked."
                if flagged["checked"]
                else ""
            ),
            evidence={
                "metric": kind,
                "n_features_tested": len(tested),
                **{f"n_{flag}": len(names) for flag, names in flagged.items()},
                "top_features": found[:SHOWN],
                **(
                    {"cv_scheme": "forward_chaining", "cv_gap": gap}
                    if data.time is not None
                    else {}
                ),
                **sample_note(ctx, ctx.data.iloc[data.rows]),
            },
            recommendations=[
                f"Check when {name} is recorded relative to the outcome."
                for name in (leaks + others)[:SHOWN]
            ]
            + (
                [
                    "If a feature is recorded before the outcome and is simply strong, name it in "
                    "checked_columns (--checked-columns). It then stops counting as a suspect."
                ]
                if others
                else []
            ),
        )


_FLAGS = ("leak", "suspect", "id_signal", "checked")


def _with_identifiers(ctx: SurveyContext, data: ModelData) -> ModelData:
    declared = {name for _, name in ctx.task.columns()}
    names = [n for n in ctx.columns_of(ColumnType.IDENTIFIER) if n not in declared]
    if not names or len(data.y) < MIN_ROWS:
        return data
    ranks = [rank_code(ctx.data[n].iloc[data.rows]) for n in names]
    return ModelData(
        x=np.column_stack([data.x, *ranks]),
        names=[*data.names, *names],
        categorical=np.append(data.categorical, np.zeros(len(names), dtype=bool)),
        y=data.y,
        labels=data.labels,
        groups=data.groups,
        rows=data.rows,
        time=data.time,
    )


def single_feature_score(
    data: ModelData, splits: Sequence[tuple[Any, Any]], random_state: int
) -> float:
    """Out-of-fold AUC or R² of one feature, over the rows that were held out."""
    shape = (len(data.y), data.n_classes) if data.labels is not None else (len(data.y),)
    predictions: Floats = np.zeros(shape)
    held = np.zeros(len(data.y), dtype=bool)
    for train, test in splits:
        predictions[test] = fit_predict(data, train, test, random_state, SMALL_MODEL)
        held[test] = True
    rows = np.flatnonzero(held)
    return score(data, rows, predictions[rows])


def rank_agreement(feature: Floats, y: Floats) -> float:
    """Squared Spearman correlation on the rows where the feature is present.

    A small model can't reproduce extreme values, so it misses a copy of a target with a long tail.
    Ranks don't care how far apart the values are.
    """
    present = ~np.isnan(feature)
    if present.sum() < MIN_ROWS:
        return float("-inf")
    a, b = rankdata(feature[present]), rankdata(y[present])
    if a.std() == 0 or b.std() == 0:
        return float("-inf")
    return float(np.corrcoef(a, b)[0, 1] ** 2)


def _screen(
    data: ModelData,
    identifiers: set[str],
    limit: int,
    rng: np.random.Generator,
    random_state: int,
) -> list[int]:
    """Every identifier, and the features with the highest mutual information if there are more
    than ``limit``."""
    features = [i for i, n in enumerate(data.names) if n not in identifiers]
    others = [i for i, n in enumerate(data.names) if n in identifiers]
    if len(features) <= limit:
        return features + others
    rows = np.arange(len(data.y))
    if len(rows) > SCREEN_ROWS:
        rows = np.sort(rng.choice(len(rows), size=SCREEN_ROWS, replace=False))
    x = data.x[np.ix_(rows, features)]
    discrete = data.categorical[features]
    # Mutual information can't take gaps: a gap is its own level, or the middle of a number.
    middle = [
        -1.0 if d or np.isnan(c).all() else float(np.nanmedian(c))
        for c, d in zip(x.T, discrete, strict=True)
    ]
    x = np.where(np.isnan(x), middle, x)
    measure = mutual_info_regression if data.labels is None else mutual_info_classif
    shared = measure(x, data.y[rows], discrete_features=discrete, random_state=random_state)
    best = np.argsort(-shared, kind="stable")[:limit]
    return [features[i] for i in sorted(best)] + others
