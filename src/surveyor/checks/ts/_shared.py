"""What the time series checks have in common (SPEC-05 4.3)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import numpy as np

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.task import TaskType
from surveyor.timeseries.panel import (
    MIN_TIMES,
    Panel,
    Series,
    Stretch,
    build_panel,
    clean,
    combine,
    per_series,
)

FORECASTING = frozenset({TaskType.FORECASTING})
REQUIRES = frozenset({"target", "time"})
TOO_FEW_TIMES = f"needs a series with at least {MIN_TIMES} valid times"
MAX_POINTS = 20_000
"""The most recent observations of one series that the heavier methods look at."""
POINT_BUDGET = 400_000
MIN_POINTS = 2_000


@dataclass(frozen=True)
class Prepared:
    series: Series
    stretch: Stretch

    @property
    def y(self) -> Any:
        return self.stretch.y


def point_limit(panel: Panel) -> int:
    """How many observations of each series the heavier methods take: all of one series up to
    20,000, fewer when a panel has many series."""
    return min(MAX_POINTS, max(MIN_POINTS, POINT_BUDGET // max(len(panel.chosen), 1)))


def prepared(ctx: SurveyContext) -> list[Prepared]:
    """Each chosen series without gaps: short gaps filled, the longest stretch kept."""

    def compute() -> list[Prepared]:
        panel = build_panel(ctx)
        limit = point_limit(panel)
        return [Prepared(s, clean(s.regular(), panel.m, limit)) for s in panel.picked()]

    return ctx.cache.get_or_compute(f"{cache_keys.TS_PANEL}:prepared", compute)


def preparation_note(panel: Panel, items: Sequence[Prepared]) -> dict[str, Any]:
    """Evidence on what was filled and left out before a method that takes no gaps."""
    filled = sum(p.stretch.n_filled for p in items)
    left_out = sum(p.stretch.n_left_out for p in items)
    note: dict[str, Any] = {}
    if filled:
        note["interpolated_points"] = filled
    if left_out:
        note["points_left_out"] = left_out
        note["points_used"] = sum(len(p.y) for p in items)
    return note


def score_series(
    ctx: SurveyContext,
    panel: Panel,
    scores: Sequence[float],
    detail: Sequence[dict[str, Any]] | None = None,
) -> tuple[float, dict[str, Any]]:
    """The score of the check from the scores of the chosen series, with the evidence that
    SPEC-05 4.4 asks of a panel. One series: its own score and no more."""
    if not panel.is_panel and len(scores) == 1:
        return float(scores[0]), {}
    show_ids = ctx.config.privacy.show_series_ids
    return combine(scores), per_series(panel, scores, show_ids, detail)


def over_series(text_one: str, text_many: Callable[[], str], panel: Panel) -> str:
    return text_many() if panel.is_panel else text_one


FIGURE_POINTS = 400


def thinned(values: Any, how: str = "mean") -> tuple[list[int], list[float]]:
    """A long series as at most ``FIGURE_POINTS`` points for a figure: the step where each
    stretch starts, and its mean, or with ``how="extreme"`` its value furthest from zero."""
    y = np.asarray(values, dtype=np.float64)
    if len(y) <= FIGURE_POINTS:
        return list(range(len(y))), [float(v) for v in y]
    edges = np.linspace(0, len(y), FIGURE_POINTS + 1).astype(np.intp)
    steps, out = [], []
    for a, b in pairwise(edges):
        if b > a:
            part = y[a:b]
            steps.append(int(a))
            out.append(float(part.mean() if how == "mean" else part[np.abs(part).argmax()]))
    return steps, out


def line_figure(
    title: str, y_label: str, series: Sequence[tuple[str, list[int], list[float]]], x_label: str
) -> dict[str, Any]:
    return {
        "title": title,
        "kind": "line",
        "data": {
            "x_label": x_label,
            "y_label": y_label,
            "markers": False,
            "series": [{"name": name, "x": x, "y": y} for name, x, y in series],
        },
    }


def steps_label(panel: Panel, item: Prepared) -> str:
    """The x axis of a figure of one series: steps, with the dates of the first and the last."""
    first = panel.when(item.series, item.stretch.start)
    last = panel.when(item.series, item.stretch.start + len(item.y) - 1)
    return f"Time step (0 is {first}, {len(item.y) - 1} is {last})"


def draws_values(ctx: SurveyContext, panel: Panel) -> bool:
    """Figures of the values are for a single series, and only when the settings allow it."""
    return not panel.is_panel and ctx.config.privacy.show_series_values
