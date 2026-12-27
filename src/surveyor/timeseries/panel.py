"""The time column and the target as series on a regular grid (SPEC-05 4.2 and 4.4).

Every time series check reads the same ``Panel``, built once per survey. A table without group
columns is a panel of one series.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from surveyor.config import SurveyConfig
from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.task import TaskSpec
from surveyor.profile import hashable, numeric_values
from surveyor.timeseries.timing import (
    Floats,
    Frequency,
    Ints,
    Times,
    detect_season,
    from_alias,
    infer_frequency,
    parse_time,
    positions,
    show_time,
    time_at,
)

if TYPE_CHECKING:
    Column = pd.Series[Any]

MIN_TIMES = 10
"""Fewer distinct times than this and nothing can be said about a series (SPEC-05 4.3)."""
CODE_LENGTH = 8
WORST_SHOWN = 10


@dataclass(frozen=True)
class Series:
    """One series: the mean of the target at each grid position that has a row."""

    label: str
    """The ID of the series as text. Reports show ``code`` unless the user asks for IDs."""
    first: int
    """The first time of the series, in nanoseconds or steps."""
    at: Ints
    """Grid positions that have a row, in order, counted from 0."""
    y: Floats
    """The mean target at each of them. NaN where no row has a value."""
    runs: slice
    """Where this series lies in the arrays that ``Panel.aggregate`` returns."""

    @property
    def code(self) -> str:
        """A short code that does not give the ID away."""
        return hashlib.sha256(self.label.encode("utf-8")).hexdigest()[:CODE_LENGTH]

    @property
    def n_obs(self) -> int:
        """Grid positions with a target value."""
        return int(np.isfinite(self.y).sum())

    def regular(self, values: Floats | None = None) -> Floats:
        """The values on every grid position from the first to the last, NaN where none is."""
        out = np.full(int(self.at[-1]) + 1 if len(self.at) else 0, np.nan)
        out[self.at] = self.y if values is None else values
        return out

    def observed(self) -> Floats:
        """The grid from the first to the last position that has a target value."""
        grid = self.regular()
        known = np.flatnonzero(np.isfinite(grid))
        return grid[known[0] : known[-1] + 1] if len(known) else grid[:0]


@dataclass(frozen=True)
class Panel:
    frequency: Frequency
    m: int
    """Observations in one season. 1 when there is none."""
    seasons: tuple[int, ...]
    """Every season length that the frequency suggests, the primary one first."""
    season_from: str
    """``config``, ``task``, ``frequency`` or ``detected``."""
    horizon: int
    series: list[Series]
    chosen: list[int]
    """The series that the checks on single series look at (SPEC-05 R-05.14)."""
    group_columns: tuple[str, ...]
    n_rows: int
    n_unparseable: int
    n_duplicate_rows: int
    """Rows that share their series and time with another row."""
    n_steps: int
    """Steps between one distinct time and the next, within a series."""
    n_irregular_steps: int
    n_times: int
    """Distinct times of the series that has the most."""
    run_of_row: Ints
    """For each row of the data its place in the aggregated arrays. -1 without a time."""
    n_runs: int
    dst_suspect: bool

    @property
    def is_panel(self) -> bool:
        return bool(self.group_columns)

    @property
    def sampled_series(self) -> bool:
        return len(self.chosen) < len(self.series)

    def picked(self) -> list[Series]:
        return [self.series[i] for i in self.chosen]

    def longest(self) -> Series:
        return max(self.series, key=lambda s: len(s.at))

    def aggregate(self, values: Floats) -> Floats:
        """The mean of another column at every grid position of every series. Slice the result
        with ``Series.runs`` and pass it to ``Series.regular``."""
        rows = np.flatnonzero((self.run_of_row >= 0) & np.isfinite(values))
        runs = self.run_of_row[rows]
        total = np.bincount(runs, weights=values[rows], minlength=self.n_runs)
        seen = np.bincount(runs, minlength=self.n_runs)
        with np.errstate(invalid="ignore", divide="ignore"):
            mean: Floats = np.where(seen > 0, total / np.maximum(seen, 1), np.nan)
        return mean

    def when(self, series: Series, position: int) -> str:
        """A grid position of a series as a date or a step number."""
        return show_time(self.frequency, time_at(self.frequency, series.first, int(position)))

    def name(self, series: Series, show_ids: bool) -> str:
        return series.label if show_ids else series.code

    def evidence(self) -> dict[str, Any]:
        """The keys that every time series check reports."""
        note: dict[str, Any] = {
            "frequency": self.frequency.label,
            "season_length": self.m,
            "horizon": self.horizon,
            "n_series": len(self.series),
        }
        if self.frequency.irregular:
            note["irregular_frequency"] = True
        if self.sampled_series:
            note.update(series_sampled=True, n_series_checked=len(self.chosen))
        return note


def settle(
    df: pd.DataFrame, task: TaskSpec, config: SurveyConfig
) -> tuple[Frequency, int, tuple[int, ...], str]:
    """The frequency and the season length of the data: given, or read from the longest series.

    Returns the frequency, the season length, every season the frequency suggests, and where the
    season length came from.
    """
    assert task.time is not None
    times = parse_time(df[task.time])
    codes = _group_codes(df, task.groups)
    rows = np.flatnonzero(times.valid)
    longest = rows
    if task.groups and len(rows):
        counts = np.bincount(codes[rows])
        longest = rows[codes[rows] == int(np.argmax(counts))]
    order = np.argsort(times.stamp[longest], kind="stable")
    longest = longest[order]
    distinct = np.unique(times.stamp[longest])
    given = from_alias(task.frequency) if task.frequency else None
    frequency = given or infer_frequency(distinct, times.is_step)
    if times.is_step and frequency.unit != "step":  # an index of steps has no calendar
        frequency = infer_frequency(distinct, True)
    seasons = frequency.seasons()
    if config.timeseries.season_length:
        return frequency, config.timeseries.season_length, seasons, "config"
    if task.season_length:
        # A task that Surveyor has filled in already says where its season came from.
        return frequency, task.season_length, seasons, task.season_length_from or "task"
    if seasons:
        return frequency, seasons[0], seasons, "frequency"
    detected = 1
    if task.target is not None and len(longest):
        y = numeric_values(df[task.target].iloc[longest], config.io.thousands)
        values = y.to_numpy(dtype=np.float64, na_value=np.nan)
        first = np.full(len(longest), times.stamp[longest][0], dtype=np.int64)
        at, _ = positions(frequency, times.stamp[longest], first)
        grid = np.full(int(at[-1]) + 1, np.nan)
        grid[at] = values
        detected = detect_season(clean(grid, 1).y)
    return frequency, detected, (detected,), "detected"


def build_panel(ctx: SurveyContext) -> Panel:
    """The panel of this survey, built once."""
    return ctx.cache.get_or_compute(cache_keys.TS_PANEL, lambda: _build(ctx))


def _build(ctx: SurveyContext) -> Panel:
    task, df = ctx.task, ctx.data
    assert task.time is not None and task.target is not None
    frequency, m, seasons, season_from = settle(df, task, ctx.config)
    times = parse_time(df[task.time])
    target = numeric_values(df[task.target], ctx.config.io.thousands)
    y = target.to_numpy(dtype=np.float64, na_value=np.nan)
    y = np.where(np.isfinite(y), y, np.nan)
    codes = _group_codes(df, task.groups)

    rows = np.flatnonzero(times.valid)
    order = np.lexsort((times.stamp[rows], codes[rows]))
    rows = rows[order]
    s, t, v = codes[rows], times.stamp[rows], y[rows]
    n = len(rows)
    new_series = np.ones(n, dtype=bool)
    new_series[1:] = s[1:] != s[:-1]
    starts = np.flatnonzero(new_series)
    first = t[starts][np.cumsum(new_series) - 1] if n else t
    at, on_grid = positions(frequency, t, first)

    new_time = new_series.copy()
    new_time[1:] |= t[1:] != t[:-1]
    time_starts = np.flatnonzero(new_time)
    rows_per_time = np.diff(np.append(time_starts, n))
    n_duplicate_rows = int(rows_per_time[rows_per_time > 1].sum())
    # A step is regular when both ends lie on the grid and at least one position apart.
    inner = ~new_series[time_starts]
    moved = np.diff(at[time_starts], prepend=0) >= 1
    fine = on_grid[time_starts] & np.roll(on_grid[time_starts], 1) & moved
    n_steps = int(inner.sum())
    n_irregular = int((inner & ~fine).sum())

    new_run = new_series.copy()
    new_run[1:] |= at[1:] != at[:-1]
    run_starts = np.flatnonzero(new_run)
    run_of_sorted = np.cumsum(new_run) - 1
    present = np.isfinite(v)
    total = np.add.reduceat(np.where(present, v, 0.0), run_starts) if n else np.zeros(0)
    seen = np.add.reduceat(present.astype(np.int64), run_starts) if n else np.zeros(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        run_y = np.where(seen > 0, total / np.maximum(seen, 1), np.nan)
    run_at, run_series = at[run_starts], s[run_starts]
    run_of_row = np.full(len(df), -1, dtype=np.int64)
    run_of_row[rows] = run_of_sorted

    labels = _group_labels(df, task.groups, codes)
    edges = np.flatnonzero(np.diff(run_series, prepend=-1, append=-1)) if n else np.zeros(1, int)
    series = [
        Series(
            label=labels(int(run_series[lo])),
            first=int(t[run_starts[lo]]),
            at=run_at[lo:hi],
            y=run_y[lo:hi],
            runs=slice(int(lo), int(hi)),
        )
        for lo, hi in pairwise(edges)
    ]
    times_per_series = np.bincount(s[time_starts]) if n else np.zeros(1, dtype=np.int64)
    return Panel(
        frequency=frequency,
        m=max(1, int(m)),
        seasons=seasons,
        season_from=season_from,
        horizon=task.horizon or 1,
        series=series,
        chosen=_choose(series, ctx.config.timeseries.max_series, ctx.rng_for("ts.panel")),
        group_columns=tuple(task.groups),
        n_rows=len(df),
        n_unparseable=len(df) - n,
        n_duplicate_rows=n_duplicate_rows,
        n_steps=n_steps,
        n_irregular_steps=n_irregular,
        n_times=int(times_per_series.max()) if n else 0,
        run_of_row=run_of_row,
        n_runs=len(run_starts),
        dst_suspect=_dst_suspect(frequency, times, len(series) == 1),
    )


def _group_codes(df: pd.DataFrame, groups: Sequence[str]) -> Ints:
    if not groups:
        return np.zeros(len(df), dtype=np.int64)
    parts = pd.DataFrame(
        {g: pd.factorize(hashable(df[g]), use_na_sentinel=False)[0] for g in groups}
    )
    return np.asarray(parts.groupby(list(parts), sort=False).ngroup(), dtype=np.int64)


def _group_labels(df: pd.DataFrame, groups: Sequence[str], codes: Ints) -> Callable[[int], str]:
    """The ID of a series as text, from the first row that has it."""
    if not groups:
        return lambda code: "series"
    _, first_rows = np.unique(codes, return_index=True)

    def label(code: int) -> str:
        row = df.iloc[int(first_rows[code])]
        return " | ".join(str(row[g]) for g in groups)

    return label


def _choose(series: list[Series], most: int, rng: np.random.Generator) -> list[int]:
    """All series, or the longest half of ``most`` and a random half of the rest (R-05.14)."""
    if len(series) <= most:
        return list(range(len(series)))
    lengths = np.array([s.n_obs for s in series])
    by_length = np.argsort(-lengths, kind="stable")
    longest = by_length[: most // 2]
    others = rng.choice(by_length[most // 2 :], size=most - len(longest), replace=False)
    return sorted(int(i) for i in np.concatenate([longest, others]))


def _dst_suspect(frequency: Frequency, times: Times, single: bool) -> bool:
    """Hourly times without a zone that skip one hour and repeat one hour in every year, in the
    same months: the mark of clocks that change for summer time (SPEC-05 4.3)."""
    if not single or frequency.unit != "h" or frequency.multiple != 1 or times.is_step:
        return False
    values = np.sort(times.stamp[times.valid])
    if len(values) < 3:
        return False
    steps = np.diff(values)
    hour = frequency.step
    stamps = values[1:].astype("datetime64[ns]")
    years = stamps.astype("datetime64[Y]").astype(np.int64)
    months = stamps.astype("datetime64[M]").astype(np.int64) % 12
    skipped, repeated = steps == 2 * hour, steps == 0
    if not skipped.any() or not repeated.any():
        return False
    if (steps[~skipped & ~repeated] != hour).any():
        return False
    per_year_skip = np.unique(years[skipped], return_counts=True)
    per_year_repeat = np.unique(years[repeated], return_counts=True)
    once = (per_year_skip[1] == 1).all() and (per_year_repeat[1] == 1).all()
    same_months = len(np.unique(months[skipped])) == 1 and len(np.unique(months[repeated])) == 1
    return bool(once and same_months)


@dataclass(frozen=True)
class Stretch:
    """A part of a series without gaps."""

    y: Floats
    start: int
    """The grid position of the first value."""
    n_filled: int
    """Positions in it that had no value and lie on a straight line between their neighbours."""
    n_left_out: int
    """Observations of the series that are not in it."""


def clean(grid: Floats, max_gap: int, last: int | None = None) -> Stretch:
    """A stretch of the series that a method without gaps can take.

    Gaps of at most ``max_gap`` positions are filled on a straight line. Of what then remains,
    the longest stretch without a gap is returned, and of that the ``last`` positions.
    """
    known = np.isfinite(grid)
    if not known.any():
        return Stretch(grid[:0], 0, 0, 0)
    at = np.flatnonzero(known)
    filled = np.interp(np.arange(len(grid)), at, grid[at])
    # A gap is long when the two observations around it are more than max_gap + 1 apart.
    cuts = np.flatnonzero(np.diff(at) > max_gap + 1)
    starts = np.concatenate([at[:1], at[cuts + 1]])
    ends = np.concatenate([at[cuts], at[-1:]])
    best = int(np.argmax(ends - starts))
    a, b = int(starts[best]), int(ends[best]) + 1
    if last is not None and b - a > last:
        a = b - last
    return Stretch(
        y=filled[a:b],
        start=a,
        n_filled=int((~known[a:b]).sum()),
        n_left_out=int(known.sum() - known[a:b].sum()),
    )


def combine(scores: Sequence[float]) -> float:
    """One score from the scores of many series: half the median and half the 10th percentile,
    so that a weak tail of series pulls it down (SPEC-05 4.4)."""
    values = np.asarray(scores, dtype=np.float64)
    return float(0.5 * np.median(values) + 0.5 * np.percentile(values, 10))


def spread(values: Sequence[float]) -> dict[str, float]:
    """How a number is distributed over the series."""
    v = np.asarray(values, dtype=np.float64)
    low, p10, mid, p90, high = np.percentile(v, [0, 10, 50, 90, 100])
    return {
        "min": float(low),
        "p10": float(p10),
        "median": float(mid),
        "p90": float(p90),
        "max": float(high),
    }


def per_series(
    panel: Panel, scores: Sequence[float], show_ids: bool, detail: Sequence[Any] | None = None
) -> dict[str, Any]:
    """The evidence of a check that scored each chosen series (SPEC-05 4.4)."""
    order = np.argsort(np.asarray(scores), kind="stable")[:WORST_SHOWN]
    picked = panel.picked()
    worst = []
    for i in order:
        entry: dict[str, Any] = {
            "series": panel.name(picked[int(i)], show_ids),
            "score": float(scores[int(i)]),
        }
        if detail is not None:
            entry.update(detail[int(i)])
        worst.append(entry)
    return {
        "n_series_scored": len(scores),
        "score_distribution": spread(scores),
        "worst_series": worst,
        "series_named_by": "id" if show_ids else "code",
    }
