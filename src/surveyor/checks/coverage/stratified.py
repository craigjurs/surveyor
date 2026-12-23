"""coverage.stratified: does one group of rows have more empty regions than the data as a whole?"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
from sklearn.feature_selection import mutual_info_classif, mutual_info_regression

from surveyor.checks._common import count, percent
from surveyor.checks.coverage.holes import COVERAGE_TASKS, NO_SPACE, space_confidence
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.coverage import geometry, regions
from surveyor.coverage.categories import Coded, category_features, class_column, encode
from surveyor.coverage.space import CoverageSpace, build_space
from surveyor.models.prep import target_values

if TYPE_CHECKING:
    Flags = npt.NDArray[np.bool_]

GROUP_COLUMNS = 2
BAD_EXCESS = 0.10
RANK_ROWS = 10_000
SHOWN_SMALL = 20


@dataclass(frozen=True)
class Group:
    label: dict[str, str]
    rows: Flags
    """One flag for each row of the coverage space."""

    @property
    def size(self) -> int:
        return int(self.rows.sum())


@register_check
class Stratified(Check):
    id = "coverage.stratified"
    version = "1.0.0"
    investigate = ("hole-characterisation",)
    category = "coverage"
    title = "Empty regions within groups"
    applies_to = COVERAGE_TASKS
    requires = frozenset({"numeric>=2"})
    config_defaults = {  # noqa: RUF012
        "good_max_excess": 0.05,
        "bad_max_excess": 0.40,
        "good_share_bad_groups": 0.0,
        "bad_share_bad_groups": 0.5,
    }
    explanation = Explanation(
        what="Repeats the search for empty regions inside each group of rows, such as each "
        "class or each category, and compares the group with the data as a whole.",
        why="Data can cover its range well overall while one group covers only a part of it. "
        "A model then knows that group in some situations only.",
        bad_means="At least one group has clearly more empty regions than the whole data. "
        "Small groups look patchier because they have fewer rows, so groups under the size "
        "limit are listed and not judged.",
        analogy="A survey that reached every age in the city, but in one district only "
        "talked to pensioners.",
        learn_more=["coverage-holes", "category-combinations"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        space = build_space(ctx)
        if space is None:
            return self.skip(NO_SPACE)
        groups, columns = _groups(ctx, space, self.id)
        if not groups:
            return self.skip("needs a category column or a class target to form groups")
        p = self.params(ctx)
        config = ctx.config.coverage
        private = ctx.config.privacy.min_label_count
        groups.sort(key=lambda g: (-g.size, sorted(g.label.items())))
        large = [g for g in groups if g.size >= config.min_group_rows]
        small = [g for g in groups if g.size < config.min_group_rows]
        too_small = [
            {
                "group": g.label if g.size >= private else {k: "<rare>" for k in g.label},
                "rows": g.size,
            }
            for g in small
        ]
        if not large:
            return self.skip(f"no group has the {config.min_group_rows} rows that mapping it needs")
        overall = regions.all_rows_holes(ctx, space).hole_fraction
        rng = ctx.rng_for(self.id)
        table: list[dict[str, Any]] = []
        for group in large[: config.max_groups]:
            found = geometry.find_holes(
                space.u[group.rows],
                hole_factor=config.hole_factor,
                n_directions=config.envelope_directions,
                quantile=config.envelope_quantile,
                grid_floor=config.grid_floor,
                rng=rng,
            )
            table.append(
                {
                    "group": group.label,
                    "rows": group.size,
                    "hole_fraction": found.hole_fraction,
                    "excess": found.hole_fraction - overall,
                    "n_inside_probes": found.n_inside,
                }
            )
        excesses = np.array([row["excess"] for row in table])
        max_excess = float(max(excesses.max(), 0.0))
        share_bad = float((excesses > BAD_EXCESS).mean())
        worst = max(table, key=lambda row: row["excess"])
        if worst["excess"] > p["good_max_excess"]:
            name = ", ".join(f"{k} = {v}" for k, v in worst["group"].items())
            summary = (
                f"In the group {name}, {percent(worst['hole_fraction'])} of the area inside its "
                f"rows is empty, against {percent(overall)} for all rows. "
                f"{count(int((excesses > BAD_EXCESS).sum()), 'group')} of {len(table)} "
                "stand out this way."
            )
            advice = [
                f"Look at where the group {name} has no rows, and decide whether to collect "
                "rows there or to limit what the model is used for in that group."
            ]
        else:
            summary = (
                f"None of the {count(len(table), 'group')} looked at has clearly more empty "
                "regions than the data as a whole."
            )
            advice = []
        if small:
            summary += f" {count(len(small), 'group')} had too few rows to judge."
        return self.result(
            score=blend(
                [
                    (ramp(max_excess, p["good_max_excess"], p["bad_max_excess"]), 0.5),
                    (ramp(share_bad, p["good_share_bad_groups"], p["bad_share_bad_groups"]), 0.5),
                ]
            ),
            confidence=space_confidence(space),
            summary=summary,
            evidence={
                "group_columns": columns,
                "hole_fraction_all": overall,
                "max_excess": max_excess,
                "share_bad_groups": share_bad,
                "n_groups": len(table),
                "n_groups_not_analysed": max(len(large) - config.max_groups, 0),
                "groups": table,
                "n_too_small": len(small),
                "too_small_to_map": too_small[:SHOWN_SMALL],
                "min_group_rows": config.min_group_rows,
                **space.evidence(),
            },
            recommendations=advice,
        )


def _groups(ctx: SurveyContext, space: CoverageSpace, name: str) -> tuple[list[Group], list[str]]:
    """Groups of rows of the coverage space: levels of up to two category columns, their
    combinations, and the classes of the target."""
    frame = ctx.data.iloc[space.rows]
    names, _ = category_features(ctx)
    target = class_column(ctx)
    coded = [encode(frame[n]) for n in names if n != target]
    coded = [c for c in coded if (c.counts > 0).sum() >= 2]
    chosen = _pick(ctx, frame, coded, name)
    groups = [g for column in chosen for g in _levels(column)]
    if len(chosen) == 2:
        a, b = chosen
        for i in np.flatnonzero(a.counts):
            for j in np.flatnonzero(b.counts):
                rows = (a.codes == i) & (b.codes == j)
                if rows.any():
                    groups.append(Group({a.name: a.labels[i], b.name: b.labels[j]}, rows))
    if target is not None:
        groups += _levels(encode(frame[target]))
    return groups, [c.name for c in chosen] + ([target] if target is not None else [])


def _levels(column: Coded) -> list[Group]:
    return [
        Group({column.name: column.labels[i]}, column.codes == i)
        for i in np.flatnonzero(column.counts)
    ]


def _pick(ctx: SurveyContext, frame: Any, coded: list[Coded], name: str) -> list[Coded]:
    """The two category columns that say most about the target, or the two with fewest levels."""
    if len(coded) <= GROUP_COLUMNS:
        return coded
    by_levels = sorted(coded, key=lambda c: (c.counts > 0).sum())
    supervised = (TaskType.CLASSIFICATION, TaskType.REGRESSION)
    if ctx.task.type not in supervised or ctx.task.target is None:
        return by_levels[:GROUP_COLUMNS]
    rng = ctx.rng_for(f"{name}:rank")
    rows = np.arange(len(frame))
    if len(rows) > RANK_ROWS:
        rows = np.sort(rng.choice(len(rows), size=RANK_ROWS, replace=False))
    y, _ = target_values(ctx, frame.iloc[rows])
    known = ~np.isnan(y)
    if known.sum() < 10 or len(np.unique(y[known])) < 2:
        return by_levels[:GROUP_COLUMNS]
    # A missing value is its own level here, so no row is lost.
    x = np.column_stack([c.codes[rows][known] + 1 for c in coded])
    estimate = (
        mutual_info_classif if ctx.task.type is TaskType.CLASSIFICATION else mutual_info_regression
    )
    seed = int(rng.integers(0, 2**31 - 1))
    information = estimate(x, y[known], discrete_features=True, random_state=seed)
    order = np.argsort(-information, kind="stable")[:GROUP_COLUMNS]
    return [coded[i] for i in order]
