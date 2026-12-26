"""Reading a time column: parsing, the frequency and the season length (SPEC-05 4.2)."""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from surveyor.profile import parse_dates

if TYPE_CHECKING:
    Column = pd.Series[Any]

Floats = npt.NDArray[np.float64]
Ints = npt.NDArray[np.int64]
Flags = npt.NDArray[np.bool_]

SECOND = 10**9
NANOSECONDS = {
    "s": SECOND,
    "min": 60 * SECOND,
    "h": 3600 * SECOND,
    "D": 86_400 * SECOND,
    "W": 7 * 86_400 * SECOND,
}
MONTHS = {"M": 1, "Q": 3, "Y": 12}
# Lengths that the most common difference is compared with when pandas finds no frequency.
NEAREST = {
    "min": 60 * SECOND,
    "h": 3600 * SECOND,
    "D": 86_400 * SECOND,
    "W": 7 * 86_400 * SECOND,
    "M": round(30.4375 * 86_400 * SECOND),
    "Q": round(91.3125 * 86_400 * SECOND),
    "Y": round(365.25 * 86_400 * SECOND),
}
WITHIN = 0.10
SEASONS = {
    "s": (60, 3600),
    "min": (60, 1440),
    "h": (24, 168),
    "D": (7, 365),
    "B": (5,),
    "W": (52,),
    "M": (12,),
    "Q": (4,),
    "Y": (1,),
}
"""SPEC-05 4.2: the first value is the primary season."""
_ALIASES = {
    "S": "s",
    "T": "min",
    "MIN": "min",
    "H": "h",
    "D": "D",
    "B": "B",
    "W": "W",
    **dict.fromkeys(("M", "ME", "MS", "BM", "BME", "BMS"), "M"),
    **dict.fromkeys(("Q", "QE", "QS", "BQ", "BQE", "BQS"), "Q"),
    **dict.fromkeys(("A", "Y", "YE", "YS", "AS", "BA", "BY", "BYE", "BAS", "BYS"), "Y"),
}
_ALIAS = re.compile(r"^(\d*)([A-Za-z]+)(?:-\w+)?$")
_BELOW_A_SECOND = frozenset({"ms", "us", "ns", "L", "U", "N"})
MIN_DETECT = 12
"""Observations below which no season is looked for in a series of steps."""


@dataclass(frozen=True)
class Times:
    """A time column as whole numbers: nanoseconds, or the steps of an integer index."""

    stamp: Ints
    valid: Flags
    is_step: bool


@dataclass(frozen=True)
class Frequency:
    """The step between two observations."""

    unit: str
    """``s``, ``min``, ``h``, ``D``, ``B``, ``W``, ``M``, ``Q``, ``Y``, ``step`` (an integer
    index) or ``other`` (a step that fits no calendar unit)."""
    multiple: int = 1
    """15 in ``15min``. For ``step`` the size of one step, for ``other`` its nanoseconds."""
    label: str = ""
    """What the report shows, such as ``D``, ``15min``, ``MS`` or ``step``."""
    irregular: bool = False
    """No calendar unit fits: the step is the most common difference (SPEC-05 4.2)."""

    @property
    def kind(self) -> str:
        if self.unit in MONTHS:
            return "months"
        return "business" if self.unit == "B" else "fixed"

    @property
    def step(self) -> int:
        """The length of one step, for a frequency with steps of equal length."""
        if self.unit in ("step", "other"):
            return self.multiple
        return NANOSECONDS[self.unit] * self.multiple

    @property
    def months(self) -> int:
        return MONTHS[self.unit] * self.multiple

    def seasons(self) -> tuple[int, ...]:
        """Season lengths from the table of SPEC-05 4.2, the primary one first. Empty for an
        index of steps, where the season is looked for in the data."""
        if self.unit in ("step", "other"):
            return ()
        table = SEASONS[self.unit]
        if self.multiple == 1:
            return table
        # The table is for single units. Every 15 minutes: 96 in a day, and no cycle of an hour.
        longer = {"s": (3600, 86_400), "min": (1440, 10_080), "h": (24, 168)}.get(self.unit, table)
        fitting = tuple(n // self.multiple for n in longer if n % self.multiple == 0)
        return tuple(n for n in fitting if n >= 2) or (1,)


def parse_time(column: Column) -> Times:
    """Dates and times as nanoseconds, or whole numbers as steps. Values that can't be read are
    not valid. Times with a zone are read as UTC."""
    n = len(column)
    nothing = Times(np.zeros(n, dtype=np.int64), np.zeros(n, dtype=bool), False)
    dtype = column.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return nothing
    if isinstance(dtype, pd.PeriodDtype):
        column = pd.Series(column.dt.to_timestamp(), index=column.index)
        dtype = column.dtype
    if pd.api.types.is_numeric_dtype(dtype):
        numbers = pd.to_numeric(column, errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan)
        whole = np.isfinite(numbers) & (np.abs(numbers) < 2**62)
        whole[whole] = numbers[whole] == np.rint(numbers[whole])
        return Times(np.where(whole, numbers, 0).astype(np.int64), whole, True)
    if not pd.api.types.is_datetime64_any_dtype(dtype):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                column = parse_dates(column.astype(object).where(column.notna(), None))
            except (ValueError, TypeError, OverflowError, AttributeError):
                return nothing
    if getattr(column.dtype, "tz", None) is not None:
        column = column.dt.tz_convert("UTC").dt.tz_localize(None)
    valid = column.notna().to_numpy()
    stamps = column.to_numpy(dtype="datetime64[ns]")
    values = stamps.astype(np.int64)
    return Times(np.where(valid, values, 0), valid, False)


def from_alias(text: str, at_start: bool = True) -> Frequency | None:
    """A pandas frequency name, old or new spelling, as a ``Frequency``. None when it is not
    one that Surveyor knows."""
    if text == "step":
        return Frequency("step", 1, "step")
    match = _ALIAS.match(text.strip())
    if match is None or match.group(2) in _BELOW_A_SECOND:  # "ms" is not a month start
        return _from_timedelta(text)
    count, name = int(match.group(1) or 1), match.group(2)
    unit = _ALIASES.get(name.upper()) or _ALIASES.get(name)
    if unit is None or count < 1:
        return _from_timedelta(text)
    if unit in MONTHS:
        start = name.upper().endswith("S") if len(name) > 1 else at_start
        return _months(MONTHS[unit] * count, start)
    return _fixed(unit, count)


def _from_timedelta(text: str) -> Frequency | None:
    try:
        step = int(pd.Timedelta(text).value)
    except (ValueError, TypeError):
        return None
    return Frequency("other", step, text, irregular=True) if step > 0 else None


def _fixed(unit: str, count: int) -> Frequency:
    """The largest unit that says the same: 60 minutes is an hour, 7 days a week."""
    for larger, smaller, factor in (("min", "s", 60), ("h", "min", 60), ("D", "h", 24)):
        if unit == smaller and count % factor == 0:
            unit, count = larger, count // factor
    if unit == "D" and count % 7 == 0:
        unit, count = "W", count // 7
    return Frequency(unit, count, f"{count if count > 1 else ''}{unit}")


def _months(months: int, at_start: bool) -> Frequency:
    edge = "S" if at_start else "E"
    for unit in ("Y", "Q", "M"):
        if months % MONTHS[unit] == 0:
            count = months // MONTHS[unit]
            return Frequency(unit, count, f"{count if count > 1 else ''}{unit}{edge}")
    raise AssertionError("every count of months is a multiple of one month")


def infer_frequency(times: Ints, is_step: bool) -> Frequency:
    """The frequency of one series from its distinct times in order (SPEC-05 4.2)."""
    steps = np.diff(times)
    steps = steps[steps > 0]
    if is_step:
        return Frequency("step", _most_common(steps) if len(steps) else 1, "step")
    if not len(steps):
        return Frequency("D", 1, "D")
    stamps = pd.DatetimeIndex(times.astype("datetime64[ns]"))
    days = stamps.day.to_numpy()
    at_start = bool((days <= 15).mean() >= 0.5)
    if len(times) >= 3:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                found = pd.infer_freq(stamps)
            except (ValueError, TypeError):
                found = None
        known = from_alias(found, at_start) if found else None
        if known is not None and not known.irregular:
            return known
    usual = _most_common(steps)
    ratio, unit = min((abs(usual / length - 1.0), unit) for unit, length in NEAREST.items())
    if ratio <= WITHIN:
        return _months(MONTHS[unit], at_start) if unit in MONTHS else _fixed(unit, 1)
    for unit in ("D", "h", "min", "s"):  # a whole number of days, hours, minutes or seconds
        if usual % NANOSECONDS[unit] == 0:
            return _fixed(unit, usual // NANOSECONDS[unit])
    return Frequency("other", usual, str(pd.Timedelta(usual)), irregular=True)


def _most_common(steps: Ints) -> int:
    values, counts = np.unique(steps, return_counts=True)
    return int(values[np.argmax(counts)])


def month_index(values: Ints) -> Ints:
    """Months since year 0, for times in nanoseconds."""
    months = values.astype("datetime64[ns]").astype("datetime64[M]").astype(np.int64)
    return np.asarray(months + 1970 * 12, dtype=np.int64)


def positions(frequency: Frequency, values: Ints, first: Ints) -> tuple[Ints, Flags]:
    """Where each time lies on the grid of its series, counted from ``first`` (the first time
    of that series), and whether it lies on the grid exactly."""
    if frequency.kind == "months":
        months = month_index(values) - month_index(first)
        return months // frequency.months, months % frequency.months == 0
    if frequency.kind == "business":
        days = values.astype("datetime64[ns]").astype("datetime64[D]")
        start = first.astype("datetime64[ns]").astype("datetime64[D]")
        count = np.busday_count(start, days) // frequency.multiple
        return np.asarray(count, dtype=np.int64), np.is_busday(days)
    step = frequency.step
    apart = values - first
    return (apart + step // 2) // step, apart % step == 0


def time_at(frequency: Frequency, first: int, position: int) -> int:
    """The time of a grid position: the way back from ``positions``."""
    if frequency.kind == "months":
        month = int(month_index(np.array([first]))[0]) + position * frequency.months - 1970 * 12
        return int(np.datetime64(month, "M").astype("datetime64[ns]").astype(np.int64))
    if frequency.kind == "business":
        day = np.datetime64(first, "ns").astype("datetime64[D]")
        moved = np.busday_offset(day, position * frequency.multiple, roll="forward")
        return int(moved.astype("datetime64[ns]").astype(np.int64))
    return first + position * frequency.step


def show_time(frequency: Frequency, value: int) -> str:
    """A time as text, as fine as the frequency."""
    if frequency.unit in ("step",):
        return str(value)
    stamp = pd.Timestamp(value)
    if frequency.unit == "Y":
        return f"{stamp:%Y}"
    if frequency.kind == "months":
        return f"{stamp:%Y-%m}"
    if frequency.unit in ("D", "B", "W"):
        return f"{stamp:%Y-%m-%d}"
    return f"{stamp:%Y-%m-%d %H:%M}"


def acf(y: Floats, lags: int) -> Floats:
    """Autocorrelation at lags 0 to ``lags``. All zero for a series that does not vary."""
    n = len(y)
    lags = max(min(lags, n - 1), 0)
    centred = y - y.mean() if n else y
    spread = float((centred * centred).sum())
    if spread <= 0 or lags < 1:
        return np.zeros(lags + 1)
    size = 1 << (2 * n - 1).bit_length()
    spectrum = np.fft.rfft(centred, size)
    products = np.fft.irfft(spectrum * np.conj(spectrum), size)[: lags + 1]
    out: Floats = products / spread
    return out


def detect_season(y: Floats) -> int:
    """The season of a series of steps: the lag from 2 to n/3 where the autocorrelation has its
    highest peak above the 95% band of white noise. 1 when there is no such peak.

    The band is the one for the highest of all the lags that are tried. The band for one lag,
    1.96 / sqrt(n), is passed somewhere by most series of pure noise when a hundred lags are
    looked at.
    """
    y = y[np.isfinite(y)]
    n = len(y)
    if n < MIN_DETECT:
        return 1
    r = acf(y, n // 3 + 1)
    last = min(n // 3, len(r) - 2)
    if last < 2:
        return 1
    band = float(norm.ppf(1.0 - 0.05 / (last - 1))) / np.sqrt(n)
    best, at = band, 1
    for lag in range(2, last + 1):
        if r[lag] > best and r[lag] > r[lag - 1] and r[lag] >= r[lag + 1]:
            best, at = float(r[lag]), lag
    return at


def pacf(y: Floats, lags: int) -> Floats:
    """Partial autocorrelation at lags 0 to ``lags`` by the Durbin-Levinson recursion: what lag k
    still says once the lags before it are accounted for. All zero for a series that does not
    vary."""
    r = acf(y, lags)
    out = np.zeros(len(r))
    if len(r) < 2 or not r.any():
        return out
    out[0] = 1.0
    phi = np.zeros(len(r))
    phi[1] = out[1] = r[1]
    for k in range(2, len(r)):
        below = 1.0 - float(phi[1:k] @ r[1:k])
        if abs(below) < 1e-12:
            break
        value = (r[k] - float(phi[1:k] @ r[k - 1 : 0 : -1])) / below
        phi[1:k] = phi[1:k] - value * phi[k - 1 : 0 : -1]
        phi[k] = out[k] = float(np.clip(value, -1.0, 1.0))
    return out
