"""coverage.reference: will the model be used where it has no training data?"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

from surveyor.checks._common import name_list, percent
from surveyor.checks.coverage.holes import COVERAGE_TASKS, space_confidence
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import RARE_LABEL
from surveyor.core.registry import register_check
from surveyor.core.schema import ColumnType
from surveyor.core.scoring import blend, ramp
from surveyor.coverage import geometry, regions
from surveyor.coverage.categories import category_features
from surveyor.coverage.space import CoverageSpace, build_space, counted_columns
from surveyor.models.prep import encode, model_features
from surveyor.profile import numeric_values

if TYPE_CHECKING:
    Floats = npt.NDArray[np.float64]

MAX_ROWS = 20_000
FOLDS = 5
TOP_FEATURES = 10
MIN_ROWS = 20
MAX_UNSEEN_LEVELS = 10
CATEGORY_TYPES = (ColumnType.CATEGORICAL, ColumnType.BOOLEAN)


@register_check
class Reference(Check):
    id = "coverage.reference"
    version = "1.0.0"
    investigate = ("deployment-shift",)
    category = "coverage"
    title = "Coverage of the data the model will meet"
    applies_to = COVERAGE_TASKS
    requires = frozenset()
    config_defaults = {  # noqa: RUF012
        "good_ooc_share": 0.02,
        "bad_ooc_share": 0.20,
        "good_adv_auc": 0.60,
        "bad_adv_auc": 0.90,
    }
    explanation = Explanation(
        what="Compares the data with a second dataset that shows where the model will be used. "
        "It counts the reference rows that are far from every training row or have a category "
        "that no training row has, and tests whether a model can tell the two datasets apart.",
        why="A model is only as good as the training data near the cases it meets. If the "
        "cases it will meet look different, its measured quality says little.",
        bad_means="Many of the cases the model will meet lie where the training data has no "
        "rows, or the two datasets are easy to tell apart.",
        analogy="Learning to drive in a quiet village and then taking the test in rush hour "
        "in the city.",
        learn_more=["adversarial-validation", "coverage-holes"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        if ctx.reference is None:
            return self.skip("no reference data was given")
        reference = ctx.reference
        p = self.params(ctx)
        features = model_features(ctx)
        shared = [name for name in features if name in reference.columns]
        missing = [name for name in features if name not in reference.columns]
        if len(reference) < MIN_ROWS or not shared:
            return self.skip(
                f"the reference data needs at least {MIN_ROWS} rows and one of the feature columns"
            )
        rng = ctx.rng_for(self.id)
        evidence: dict[str, Any] = {
            "reference_rows": len(reference),
            "n_shared_columns": len(shared),
            "missing_columns": missing,
            "extra_columns": [str(c) for c in reference.columns if c not in ctx.data.columns][:20],
        }
        parts: list[tuple[float, float]] = []
        sentences: list[str] = []
        advice: list[str] = []
        confidence = 1.0

        if len(reference) > MAX_ROWS:
            rows = np.sort(rng.choice(len(reference), size=MAX_ROWS, replace=False))
            reference = reference.iloc[rows]
        far = np.zeros(len(reference), dtype=bool)
        judged = np.zeros(len(reference), dtype=bool)
        space = build_space(ctx)
        if space is not None and all(name in reference.columns for name in space.columns):
            ooc = self._out_of_coverage(ctx, space, reference)
            if ooc is not None:
                far, judged = ooc.pop("far"), ooc.pop("judged")
                evidence.update(ooc, **space.evidence())
                confidence = space_confidence(space)
                sentences.append(
                    f"{percent(ooc['ooc_share'])} of the reference rows are far from every "
                    "training row."
                )
        unseen = np.zeros(len(reference), dtype=bool)
        if ctx.config.coverage.count_unseen_levels:
            unseen, levels = self._unseen_levels(ctx, reference)
            evidence["unseen_level_share"] = float(unseen.mean())
            evidence["unseen_levels"] = levels[:MAX_UNSEEN_LEVELS]
            if levels:
                first = levels[0]
                where = first["column"]
                if first["level"] != RARE_LABEL:
                    where += f" = {first['level']}"
                sentences.append(
                    f"{percent(float(unseen.mean()))} have a value that no training row has, "
                    f"most often {'in ' if first['level'] == RARE_LABEL else ''}{where}."
                )
        counted = judged | unseen
        if counted.any():
            share = float((far | unseen)[counted].mean())
            evidence["not_covered_share"] = share
            parts.append((ramp(share, p["good_ooc_share"], p["bad_ooc_share"]), 0.6))
            if share > p["good_ooc_share"]:
                advice.append(
                    "Collect training rows in the regions and for the values listed, or don't "
                    "use the model for such cases."
                )
        adversarial = self._adversarial(ctx, reference, shared, rng)
        if adversarial is not None:
            evidence.update(adversarial)
            auc = adversarial["adv_auc"]
            parts.append((ramp(auc, p["good_adv_auc"], p["bad_adv_auc"]), 0.4))
            sentences.append(
                f"A model tells training rows from reference rows with an AUC of {auc:.2f} "
                "(0.5 means they look alike)."
            )
            if auc > p["good_adv_auc"] and adversarial["top_features"]:
                names = [entry["feature"] for entry in adversarial["top_features"][:3]]
                advice.append(
                    f"Compare {name_list(names)} between the two datasets: they differ most."
                )
        if missing:
            sentences.append(
                f"The reference data lacks {name_list(missing)}, so "
                f"{'it was' if len(missing) == 1 else 'they were'} left out."
            )
        if not parts:
            return self.skip("the reference data has too few usable rows in the feature columns")
        return self.result(
            score=blend(parts),
            confidence=confidence,
            summary=" ".join(sentences),
            evidence=evidence,
            recommendations=advice,
        )

    def _out_of_coverage(
        self,
        ctx: SurveyContext,
        space: CoverageSpace,
        reference: pd.DataFrame,
    ) -> dict[str, Any] | None:
        thousands = ctx.config.io.thousands
        x = np.column_stack(
            [
                numeric_values(reference[name], thousands).to_numpy(dtype=np.float64)
                for name in space.columns
            ]
        )
        x[~np.isfinite(x)] = np.nan
        if space.imputed:
            x = np.where(np.isnan(x), space.medians, x)
        complete = ~np.isnan(x).any(axis=1)
        dropped = int((~complete).sum())
        x = x[complete]
        if len(x) < MIN_ROWS:
            return None
        # No clipping: a reference row beyond the range of the training data must stay beyond it.
        points = space.transform(x, clip=False)
        tau = regions.all_rows_holes(ctx, space).tau
        far = geometry.nearest_distance(geometry.neighbours(space.u), points) > tau
        outside = points[far]
        far_rows = np.zeros(len(complete), dtype=bool)
        far_rows[np.flatnonzero(complete)[far]] = True
        found = geometry.regions(outside, geometry.REGION_EPS * tau)
        described = [
            regions.describe(
                space,
                outside[region.probes],
                row_share=len(region.probes) / len(points),
                n_rows=len(region.probes),
            )
            for region in found[: geometry.MAX_REGIONS]
        ]
        return {
            "ooc_share": float(far.mean()),
            "reference_rows_mapped": len(points),
            "reference_rows_dropped_missing": dropped,
            "tau": tau,
            "regions": described,
            "far": far_rows,
            "judged": complete,
        }

    def _unseen_levels(
        self, ctx: SurveyContext, reference: pd.DataFrame
    ) -> tuple[npt.NDArray[np.bool_], list[dict[str, Any]]]:
        """Reference rows with a value, in a column that is counted, that no training row has."""
        private = ctx.config.privacy.min_label_count
        thousands = ctx.config.io.thousands
        numeric = set(counted_columns(ctx))
        unseen = np.zeros(len(reference), dtype=bool)
        levels: list[dict[str, Any]] = []
        for name in category_features(ctx)[0]:
            if name not in reference.columns:
                continue
            if name in numeric:
                known = set(numeric_values(ctx.data[name], thousands).dropna().unique())
                values: pd.Series[Any] = numeric_values(reference[name], thousands)
            else:
                known = set(ctx.data[name].dropna().astype(str).unique())
                values = reference[name].astype(object).map(str, na_action="ignore")
            new = (values.notna() & ~values.isin(known)).to_numpy()
            unseen |= new
            counts: dict[str, int] = {}
            for level, rows in values[new].value_counts().items():
                label = f"{level:g}" if name in numeric else str(level)
                label = label if rows >= private else RARE_LABEL
                counts[label] = counts.get(label, 0) + int(rows)
            levels += [
                {"column": name, "level": label, "rows": rows, "row_share": rows / len(reference)}
                for label, rows in counts.items()
            ]
        levels.sort(key=lambda entry: (-entry["rows"], entry["column"], entry["level"]))
        return unseen, levels

    def _adversarial(
        self,
        ctx: SurveyContext,
        reference: pd.DataFrame,
        shared: list[str],
        rng: np.random.Generator,
    ) -> dict[str, Any] | None:
        size = min(len(ctx.data), len(reference), MAX_ROWS)
        if size < MIN_ROWS:
            return None
        train = ctx.data.iloc[np.sort(rng.choice(len(ctx.data), size=size, replace=False))]
        other = reference.iloc[np.sort(rng.choice(len(reference), size=size, replace=False))]
        both = pd.concat([train[shared], other[shared]], ignore_index=True)
        categorical = np.array([ctx.schema[name].inferred in CATEGORY_TYPES for name in shared])
        thousands = ctx.config.io.thousands
        columns = []
        for name, is_category in zip(shared, categorical, strict=True):
            if is_category:
                columns.append(encode(both[name].astype(object).map(str, na_action="ignore")))
            else:
                values = numeric_values(both[name], thousands).to_numpy(dtype=np.float64, copy=True)
                values[~np.isfinite(values)] = np.nan
                columns.append(values)
        x = np.column_stack(columns)
        y = np.repeat([0, 1], size)
        seed = int(rng.integers(0, 2**31 - 1))
        folds = StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=seed)
        scores = np.zeros(len(y))
        first: tuple[Any, Any] | None = None
        for train_rows, test_rows in folds.split(x, y):
            model = HistGradientBoostingClassifier(
                max_iter=100, categorical_features=categorical, random_state=seed
            ).fit(x[train_rows], y[train_rows])
            scores[test_rows] = model.predict_proba(x[test_rows])[:, 1]
            if first is None:
                first = (model, test_rows)
        auc = float(roc_auc_score(y, scores))
        assert first is not None
        model, test_rows = first
        importance = permutation_importance(
            model, x[test_rows], y[test_rows], scoring="roc_auc", n_repeats=3, random_state=seed
        ).importances_mean
        order = np.argsort(-importance, kind="stable")[:TOP_FEATURES]
        return {
            "adv_auc": auc,
            "adversarial_rows_each": size,
            "top_features": [
                {"feature": shared[i], "importance": float(importance[i])}
                for i in order
                if importance[i] > 0
            ],
        }
