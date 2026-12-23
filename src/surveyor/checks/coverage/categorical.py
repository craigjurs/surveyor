"""coverage.categorical: rare categories and combinations of categories that are missing."""

from __future__ import annotations

from itertools import combinations
from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.coverage.holes import COVERAGE_TASKS
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.coverage.categories import Coded, category_features, class_column, encode

MAX_PAIR_COLUMNS = 20
MAX_COMBINATIONS = 10_000
SHOWN = 20


@register_check
class Categorical(Check):
    id = "coverage.categorical"
    version = "1.0.0"
    investigate = ("category-gaps",)
    category = "coverage"
    title = "Rare categories and missing combinations"
    applies_to = COVERAGE_TASKS
    requires = frozenset()  # it says itself when there is no column to count: see run()
    config_defaults = {  # noqa: RUF012
        "good_gap_rate": 0.02,
        "bad_gap_rate": 0.30,
        "good_rare_level_share": 0.02,
        "bad_rare_level_share": 0.20,
    }
    explanation = Explanation(
        what="Counts the rows in each category, and in each combination of two categories. It "
        "flags combinations with few rows where the sizes of the two categories say there "
        "should be many.",
        why="A model can't learn a combination it has hardly seen. Both categories can look "
        "well covered while the two together are missing.",
        bad_means="Some categories have too few rows to learn from, or some combinations that "
        "should be common are absent. Predictions for those cases are guesses.",
        analogy="A shop that sells every size and every colour, but has no large red shirt on "
        "the shelf.",
        learn_more=["category-combinations"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        names, excluded = category_features(ctx)
        target = class_column(ctx)
        if target is not None and target not in names:
            names = [*names, target]
        if not names:
            return self.skip("needs a category column with at most 50 levels")
        p = self.params(ctx)
        min_cell = ctx.config.coverage.min_cell
        private = ctx.config.privacy.min_label_count
        columns = [encode(ctx.data[name]) for name in names]
        n = len(ctx.data)

        rare: list[dict[str, Any]] = [
            {"column": c.name, "level": c.label(int(code), private), "rows": int(c.counts[code])}
            for c in columns
            for code in np.flatnonzero(c.counts < min_cell)
        ]
        rare.sort(key=lambda entry: (-int(entry["rows"]), entry["column"], entry["level"]))
        rare_rows = sum(int(entry["rows"]) for entry in rare)
        rare_share = rare_rows / (n * len(columns)) if n else 0.0

        by_levels = sorted(columns, key=lambda c: c.n_levels)[:MAX_PAIR_COLUMNS]
        gaps: list[dict[str, Any]] = []
        n_judged = n_thin = n_gaps = 0
        for a, b in combinations(by_levels, 2):
            observed, expected = _table(a, b)
            judged = expected >= 2 * min_cell
            gap = judged & (observed < min_cell)
            n_judged += int(judged.sum())
            n_thin += int((expected < min_cell).sum())
            n_gaps += int(gap.sum())
            for i, j in zip(*np.nonzero(gap), strict=True):
                gaps.append(
                    {
                        "columns": [a.name, b.name],
                        "levels": [a.label(int(i), private), b.label(int(j), private)],
                        "rows": int(observed[i, j]),
                        "expected_rows": float(expected[i, j]),
                    }
                )
        gaps.sort(key=lambda entry: (-entry["expected_rows"], entry["columns"], entry["levels"]))
        gap_rate = n_gaps / n_judged if n_judged else 0.0

        evidence: dict[str, Any] = {
            "n_columns": len(columns),
            "columns": names,
            "excluded_columns": excluded,
            "min_cell": min_cell,
            "n_rare_levels": len(rare),
            "rare_level_share": rare_share,
            "rare_levels": rare[:SHOWN],
            "n_pairs": len(by_levels) * (len(by_levels) - 1) // 2,
            "n_cells_judged": n_judged,
            "n_thin_cells": n_thin,
            "n_gap_cells": n_gaps,
            "gap_rate": gap_rate,
            "unexpected_gaps": gaps[:SHOWN],
            **_combinations(columns, min_cell, private),
        }
        parts = []
        advice = []
        if gaps:
            top = gaps[0]
            parts.append(
                f"{count(n_gaps, 'combination')} of two categories should be common and "
                f"{'is' if n_gaps == 1 else 'are'} not. The largest: {top['columns'][0]} = "
                f"{top['levels'][0]} with {top['columns'][1]} = {top['levels'][1]} has "
                f"{count(top['rows'], 'row')}, where about {top['expected_rows']:,.0f} would be "
                "expected."
            )
            advice.append(
                "Find out whether the missing combinations can't occur or were not collected. "
                "Collect rows for those that can occur."
            )
        if rare:
            n_columns = len({entry["column"] for entry in rare})
            parts.append(
                f"{len(rare):,} {'category' if len(rare) == 1 else 'categories'} in "
                f"{count(n_columns, 'column')} {'has' if len(rare) == 1 else 'have'} fewer than "
                f"{min_cell} rows ({percent(rare_share)} of the values)."
            )
            advice.append(
                "Merge rare categories into a broader one, or collect more rows for them."
            )
        if not parts:
            parts.append(
                f"Every category has at least {min_cell} rows, and no expected combination of "
                "two categories is missing."
            )
        return self.result(
            score=blend(
                [
                    (ramp(gap_rate, p["good_gap_rate"], p["bad_gap_rate"]), 0.7),
                    (ramp(rare_share, p["good_rare_level_share"], p["bad_rare_level_share"]), 0.3),
                ]
            ),
            summary=" ".join(parts),
            evidence=evidence,
            recommendations=advice,
        )


def _table(a: Coded, b: Coded) -> tuple[Any, Any]:
    """Rows in each cell of two columns, and the rows expected if the two were independent."""
    both = (a.codes >= 0) & (b.codes >= 0)
    observed = np.zeros((a.n_levels, b.n_levels), dtype=np.int64)
    np.add.at(observed, (a.codes[both], b.codes[both]), 1)
    total = observed.sum()
    if total == 0:
        return observed, np.zeros(observed.shape)
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0)) / total
    return observed, expected


def _combinations(columns: list[Coded], min_cell: int, private: int) -> dict[str, Any]:
    """Every combination of all the columns, when there are at most 10,000 of them."""
    sizes = [c.n_levels for c in columns]
    total = int(np.prod(sizes, dtype=np.float64)) if sizes else 0
    if len(columns) < 2 or total > MAX_COMBINATIONS or min(sizes) == 0:
        return {"n_combinations": total, "combinations_counted": False}
    complete = np.all([c.codes >= 0 for c in columns], axis=0)
    codes = [c.codes[complete] for c in columns]
    observed = np.bincount(np.ravel_multi_index(codes, sizes), minlength=total)
    n = int(complete.sum())
    expected = np.full(total, float(n))
    for axis, (column_codes, size) in enumerate(zip(codes, sizes, strict=True)):
        share = np.bincount(column_codes, minlength=size) / max(n, 1)
        shape = [1] * len(sizes)
        shape[axis] = size
        expected = (expected.reshape(sizes) * share.reshape(shape)).ravel()
    empty = np.flatnonzero(observed == 0)
    order = empty[np.argsort(-expected[empty], kind="stable")][:SHOWN]
    shown = []
    for flat in order:
        levels = np.unravel_index(flat, sizes)
        shown.append(
            {
                "levels": {
                    c.name: c.label(int(code), private)
                    for c, code in zip(columns, levels, strict=True)
                },
                "expected_rows": float(expected[flat]),
            }
        )
    return {
        "n_combinations": total,
        "combinations_counted": True,
        "n_empty_combinations": len(empty),
        "n_thin_combinations": int(((observed > 0) & (observed < min_cell)).sum()),
        "empty_combinations": shown,
    }
