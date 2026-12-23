"""quality.missing: how much is missing, and whether the gaps follow a pattern."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.checks._common import name_list, numeric_column, percent, sample_note
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import product
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.profile import as_float_matrix, hashable

Floats = npt.NDArray[np.float64]

MAX_GAPPY_COLUMNS = 50
MAX_LEVELS = 50
MAX_PAIRS = 20


@register_check
class Missing(Check):
    id = "quality.missing"
    version = "1.0.1"
    investigate = ("missing-patterns",)
    category = "quality"
    title = "Missing values"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(
        what="Counts empty cells, and looks for other columns that predict where the gaps are.",
        why="Most models can't use an empty cell. Someone has to drop the row or fill in a guess, "
        "and both can bend the result.",
        bad_means="Many cells are empty, or some columns are mostly empty.",
        analogy="A survey with skipped questions still tells you something. If only unhappy "
        "customers skipped a question, the answers you have paint too rosy a picture.",
        learn_more=["missing-data"],
    )
    config_defaults = {  # noqa: RUF012
        "good_cell_rate": 0.02,
        "bad_cell_rate": 0.30,
        "col_drop_threshold": 0.50,
        "informative_threshold": 0.30,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        features = ctx.feature_columns()
        if not features:
            return self.skip("needs a feature column")
        gaps = ctx.data[features].isna()
        rates = {name: ctx.schema[name].missing_rate for name in features}
        cell_rate = sum(rates.values()) / len(features)
        mostly_empty = [n for n in features if rates[n] > p["col_drop_threshold"]]
        frac_over = len(mostly_empty) / len(features)
        by_rate = sorted((n for n in features if rates[n] > 0), key=lambda n: -rates[n])

        sample = ctx.sample(ctx.config.max_rows, "missing")
        partial = [n for n in by_rate if 0.01 <= rates[n] <= 0.99][:MAX_GAPPY_COLUMNS]
        pairs = _informative_pairs(ctx, sample, partial, p["informative_threshold"])

        advice = []
        if mostly_empty:
            advice.append(
                f"Over {percent(p['col_drop_threshold'])} of the values are missing in "
                f"{name_list(mostly_empty)}. Consider dropping these columns or collecting more."
            )
        related: dict[str, list[str]] = {}
        for pair in pairs:
            related.setdefault(str(pair["column"]), []).append(str(pair["related_to"]))
        advice += [
            f"Whether {column} is missing depends on {name_list(others, 3)}. Filling the gaps and "
            "adding a missing indicator is safer than dropping rows."
            for column, others in list(related.items())[:5]
        ]
        score = blend(
            [
                (
                    ramp(
                        cell_rate,
                        good=p["good_cell_rate"],
                        bad=p["bad_cell_rate"],
                        higher_is_better=False,
                    ),
                    0.6,
                ),
                (ramp(frac_over, good=0.0, bad=0.50), 0.4),
            ]
        )
        summary = (
            f"{percent(cell_rate)} of the cells are missing, in {len(by_rate)} of "
            f"{len(features)} columns."
            if by_rate
            else "No values are missing."
        )
        return self.result(
            score=score,
            summary=summary,
            evidence={
                "cell_rate": cell_rate,
                "row_rate": float(gaps.any(axis=1).mean()),
                "frac_cols_over_50": frac_over,
                "columns": [{"name": n, "missing_rate": rates[n]} for n in by_rate],
                "informative_pairs": pairs,
                **(sample_note(ctx, sample) if partial else {}),
            },
            recommendations=advice,
        )


def _informative_pairs(
    ctx: SurveyContext, sample: pd.DataFrame, partial: list[str], threshold: float
) -> list[dict[str, object]]:
    """Columns whose values go with a gap elsewhere, strongest first."""
    if not partial:
        return []
    flags = sample[partial].isna().to_numpy(dtype="float64")
    found: list[tuple[str, str, str, float]] = []

    numeric = ctx.numeric_columns()
    if numeric:
        values = as_float_matrix([numeric_column(ctx, n).loc[sample.index] for n in numeric])
        strength = np.abs(pairwise_correlation(flags, values))
        found += [
            (partial[i], numeric[j], "point_biserial", float(strength[i, j]))
            for i, j in np.argwhere(strength >= threshold)
            if partial[i] != numeric[j]
        ]
    for name in ctx.categorical_columns(max_levels=MAX_LEVELS):
        codes, levels = pd.factorize(hashable(sample[name]))
        for i, column in enumerate(partial):
            if column == name:
                continue
            value = cramers_v(flags[:, i].astype(np.intp), codes, len(levels))
            if value >= threshold:
                found.append((column, name, "cramers_v", value))
    found.sort(key=lambda f: (-f[3], f[0], f[1]))
    return [
        {"column": c, "related_to": r, "measure": m, "value": v} for c, r, m, v in found[:MAX_PAIRS]
    ]


def pairwise_correlation(flags: Floats, values: Floats) -> Floats:
    """Pearson correlation of each 0/1 flag with each column, on the rows where the column has a
    value. With a 0/1 flag this is the point-biserial correlation. 0 where nothing varies."""
    present = ~np.isnan(values)
    with np.errstate(all="ignore"):
        biggest = np.nanmax(np.where(present, np.abs(values), 0.0), axis=0, initial=0.0)
        scaled = np.where(present, values / np.where(biggest > 0, biggest, 1.0), 0.0)
        n = present.sum(axis=0).astype("float64")
        centred = np.where(present, scaled - scaled.sum(axis=0) / np.maximum(n, 1), 0.0)
        mean_flag = product(flags.T, present) / np.maximum(n, 1)
        covariance = product(flags.T, centred) / np.maximum(n, 1)
        spread = np.sqrt((centred**2).sum(axis=0) / np.maximum(n, 1))
        out = covariance / (np.sqrt(mean_flag * (1 - mean_flag)) * spread)
    out[~np.isfinite(out)] = 0.0
    clipped: Floats = np.clip(out, -1.0, 1.0)
    return clipped


def cramers_v(rows: npt.NDArray[np.intp], codes: npt.NDArray[np.intp], n_levels: int) -> float:
    """Bias-corrected Cramér's V (Bergsma 2013) of a 0/1 flag and level codes (-1 is missing)."""
    keep = codes >= 0
    n = int(keep.sum())
    if n < 2:
        return 0.0
    table = np.zeros((2, n_levels))
    np.add.at(table, (rows[keep], codes[keep]), 1)
    table = table[:, table.sum(axis=0) > 0]
    table = table[table.sum(axis=1) > 0]
    r, k = table.shape
    if r < 2 or k < 2:
        return 0.0
    expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / n
    phi2 = float(((table - expected) ** 2 / expected).sum()) / n
    phi2 = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
    smaller = min(r - (r - 1) ** 2 / (n - 1), k - (k - 1) ** 2 / (n - 1)) - 1
    return min(1.0, float(np.sqrt(phi2 / smaller))) if smaller > 0 else 0.0
