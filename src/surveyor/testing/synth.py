"""Seeded synthetic data and planted flaws (SPEC-00 4.10).

Every function returns a new DataFrame and never changes its input. Functions that belong to a
later phase have their signature here and raise ``NotImplementedError``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal, NoReturn

import numpy as np
import numpy.typing as npt
import pandas as pd

from surveyor.core.rng import child_generator

Floats = npt.NDArray[np.float64]

TARGET = "target"
_MECHANISM_SLOPE = 4.0
"""How strongly MAR and MNAR missingness follow the driving column."""


def make_tabular(
    n: int = 1000,
    n_numeric: int = 5,
    n_categorical: int = 2,
    n_classes: int = 2,
    task: str = "classification",
    signal: float = 1.0,
    seed: int = 0,
) -> tuple[pd.DataFrame, str]:
    """Clean tabular data. Returns the frame and the name of its target column.

    Numeric features ``x0, x1, ...`` are correlated standard normals. Categorical features
    ``c0, c1, ...`` have 3 to 5 levels and do not affect the target.
    """
    if task not in ("classification", "regression"):
        raise ValueError(f"task must be 'classification' or 'regression', not {task!r}")
    rng = child_generator(seed, "synth:make_tabular")
    x = rng.standard_normal((n, n_numeric)) @ _correlation_root(n_numeric, rng).T
    columns: dict[str, Any] = {f"x{i}": x[:, i] for i in range(n_numeric)}
    for i in range(n_categorical):
        n_levels = int(rng.integers(3, 6))
        shares = rng.dirichlet(np.full(n_levels, 5.0))
        levels = np.array([f"level_{chr(ord('a') + k)}" for k in range(n_levels)])
        columns[f"c{i}"] = levels[rng.choice(n_levels, size=n, p=shares)]

    weights = rng.standard_normal(n_numeric)
    score = x @ weights * signal + rng.standard_normal(n)
    if task == "regression":
        columns[TARGET] = score
    else:
        inner = np.linspace(0, 1, n_classes + 1)[1:-1]
        cuts = np.quantile(score, inner) if n else np.zeros(len(inner))
        columns[TARGET] = np.searchsorted(cuts, score, side="right").astype(np.int64)
    return pd.DataFrame(columns), TARGET


def _correlation_root(p: int, rng: np.random.Generator) -> Floats:
    """A matrix ``L`` with ``L @ L.T`` a random correlation matrix.

    Eigenvalues come from Uniform(0.5, 1.5) and the rotation is random. The rows are then scaled to
    unit length, so each feature keeps variance 1.
    """
    if p == 0:
        return np.zeros((0, 0))
    q, r = np.linalg.qr(rng.standard_normal((p, p)))
    rotation = q * np.sign(np.diag(r))
    root = rotation * np.sqrt(rng.uniform(0.5, 1.5, size=p))
    scaled: Floats = root / np.linalg.norm(root, axis=1, keepdims=True)
    return scaled


def with_missing(
    df: pd.DataFrame,
    rate: float,
    cols: Sequence[str] | None = None,
    pattern: Literal["mcar", "mar", "mnar"] = "mcar",
    driver: str | None = None,
    seed: int = 0,
) -> pd.DataFrame:
    """Blank ``round(rate * rows)`` cells in each of ``cols`` (default: every column).

    - ``mcar``: cells are picked at random.
    - ``mar``: rows with a high ``driver`` value are more likely to lose cells. The driver itself
      stays complete. It defaults to the first numeric column.
    - ``mnar``: high values of a column are the ones more likely to go missing from it.
    """
    _check_rate(rate)
    if pattern not in ("mcar", "mar", "mnar"):
        raise ValueError(f"pattern must be 'mcar', 'mar' or 'mnar', not {pattern!r}")
    if pattern == "mar" and driver is None:
        numeric = df.select_dtypes("number").columns
        if len(numeric) == 0:
            raise ValueError("pattern 'mar' needs a driver column")
        driver = str(numeric[0])
    rng = child_generator(seed, "synth:with_missing")
    out = df.copy()
    n_blank = round(rate * len(df))
    for col in df.columns if cols is None else cols:
        if pattern == "mar" and col == driver:
            continue
        # Adding Gumbel noise to log-weights and taking the top k draws k rows without
        # replacement in proportion to the weights, so the rate is exact.
        keys = rng.gumbel(size=len(df))
        if pattern != "mcar":
            keys += _MECHANISM_SLOPE * _rank_position(df[driver if pattern == "mar" else col])
        blank = np.zeros(len(df), dtype=bool)
        blank[np.argsort(-keys, kind="stable")[:n_blank]] = True
        out[col] = df[col].mask(blank)
    return out


def _rank_position(column: pd.Series[Any]) -> Floats:
    """Ranks spread over [-1, 1]. Text is ranked by its sorted order."""
    values = column
    if not pd.api.types.is_numeric_dtype(column.dtype):
        values = pd.Series(pd.factorize(column, sort=True)[0], index=column.index)
    ranks = values.rank(method="average", na_option="keep").fillna(0).to_numpy(dtype=float)
    top = max(float(ranks.max()), 1.0) if len(ranks) else 1.0
    position: Floats = 2.0 * ranks / top - 1.0
    return position


def with_duplicates(
    df: pd.DataFrame, rate: float, ignore_cols: Sequence[str] | None = None, seed: int = 0
) -> pd.DataFrame:
    """Overwrite ``round(rate * rows)`` rows with copies of the rows that stay.

    The number of rows does not change, so ``df.duplicated().mean()`` equals ``rate`` when the
    input has no duplicates. ``ignore_cols`` keep their own values, for copies that differ only by
    an ID.
    """
    _check_rate(rate)
    n_copies = round(rate * len(df))
    if n_copies >= len(df) and n_copies > 0:
        raise ValueError("rate leaves no original row to copy")
    rng = child_generator(seed, "synth:with_duplicates")
    order = rng.permutation(len(df))
    copies, originals = order[:n_copies], order[n_copies:]
    source = np.arange(len(df))
    if n_copies:
        source[copies] = rng.choice(originals, size=n_copies)
    out = df.iloc[source].set_axis(df.index, axis=0)
    for col in ignore_cols or ():
        out[col] = df[col].array
    return out


def with_outliers(
    df: pd.DataFrame,
    rate: float,
    cols: Sequence[str] | None = None,
    magnitude: float = 8.0,
    seed: int = 0,
) -> pd.DataFrame:
    """Replace ``round(rate * rows)`` cells in each of ``cols`` (default: every float column) with
    values about ``magnitude`` robust standard deviations from the median, on either side."""
    _check_rate(rate)
    rng = child_generator(seed, "synth:with_outliers")
    out = df.copy()
    floats = [c for c in df.columns if pd.api.types.is_float_dtype(df[c].dtype)]
    for col in floats if cols is None else cols:
        values = df[col].to_numpy(dtype=float, copy=True)
        middle = np.nanmedian(values)
        spread = np.nanmedian(np.abs(values - middle)) / 0.6745 or np.nanstd(values) or 1.0
        rows = rng.choice(len(df), size=round(rate * len(df)), replace=False)
        side = rng.choice([-1.0, 1.0], size=len(rows))
        values[rows] = middle + side * spread * magnitude * rng.uniform(1.0, 1.25, size=len(rows))
        out[col] = values
    return out


def with_constant(
    df: pd.DataFrame, n_cols: int = 1, quasi: bool = False, seed: int = 0
) -> pd.DataFrame:
    """Add columns ``constant0, constant1, ...`` that hold one value.

    With ``quasi``, 1% of the rows (rounded down) hold another value.
    """
    rng = child_generator(seed, "synth:with_constant")
    out = df.copy()
    for i in range(n_cols):
        values = np.full(len(df), "same", dtype=object)
        if quasi:
            values[rng.choice(len(df), size=len(df) // 100, replace=False)] = "other"
        out[f"constant{i}"] = values
    return out


def with_mixed_types(df: pd.DataFrame, col: str, rate: float, seed: int = 0) -> pd.DataFrame:
    """Store ``col`` as text and replace ``round(rate * rows)`` of its cells with words."""
    _check_rate(rate)
    rng = child_generator(seed, "synth:with_mixed_types")
    values = np.array([None if pd.isna(v) else str(v) for v in df[col]], dtype=object)
    rows = rng.choice(len(df), size=round(rate * len(df)), replace=False)
    values[rows] = rng.choice(["unknown", "not recorded", "see notes"], size=len(rows))
    out = df.copy()
    out[col] = values
    return out


def _check_rate(rate: float) -> None:
    if not 0.0 <= rate <= 1.0:
        raise ValueError(f"rate must be between 0 and 1, not {rate}")


def with_leakage(
    df: pd.DataFrame,
    target: str,
    kind: Literal["copy", "noisy_copy", "post_event"] = "copy",
    seed: int = 0,
) -> pd.DataFrame:
    """Add a column ``leak`` that gives the target away.

    - ``copy``: the target itself.
    - ``noisy_copy``: the target, or its class code, plus noise of 0.3 standard deviations.
    - ``post_event``: a number that is only filled in for high targets or the last class, as if
      it were recorded after the outcome.
    """
    if kind not in ("copy", "noisy_copy", "post_event"):
        raise ValueError(f"kind must be 'copy', 'noisy_copy' or 'post_event', not {kind!r}")
    rng = child_generator(seed, "synth:with_leakage")
    out = df.copy()
    if kind == "copy":
        out["leak"] = df[target]
        return out
    values = _as_numbers(df[target])
    noise = rng.standard_normal(len(df))
    if kind == "noisy_copy":
        out["leak"] = values + 0.3 * np.nanstd(values) * noise
    else:
        number = pd.api.types.is_float_dtype(df[target].dtype)
        after = values > np.nanmedian(values) if number else values == np.nanmax(values)
        out["leak"] = np.where(after, noise, np.nan)
    return out


def with_imbalance(
    df: pd.DataFrame, target: str, minority_share: float, seed: int = 0
) -> pd.DataFrame:
    """Drop rows until the smallest class has about ``minority_share`` of those that are left.

    At least one row of it stays. With equal class sizes, the last class in sorted order shrinks.
    """
    if not 0.0 < minority_share < 1.0:
        raise ValueError(f"minority_share must be between 0 and 1, not {minority_share}")
    rng = child_generator(seed, "synth:with_imbalance")
    counts = df[target].value_counts().sort_index(ascending=False)
    minority = np.flatnonzero((df[target] == counts.idxmin()).to_numpy())
    others = np.flatnonzero((df[target] != counts.idxmin()).to_numpy())
    odds = minority_share / (1.0 - minority_share)
    if len(minority) > odds * len(others):
        minority = rng.choice(minority, size=max(1, round(odds * len(others))), replace=False)
    else:
        others = rng.choice(others, size=round(len(minority) / odds), replace=False)
    return df.iloc[np.sort(np.concatenate([minority, others]))].reset_index(drop=True)


def with_label_noise(df: pd.DataFrame, target: str, rate: float, seed: int = 0) -> pd.DataFrame:
    """Give ``round(rate * rows)`` rows a wrong target.

    A class becomes one of the other classes. A number is swapped with that of another chosen row.
    """
    _check_rate(rate)
    rng = child_generator(seed, "synth:with_label_noise")
    rows = rng.choice(len(df), size=round(rate * len(df)), replace=False)
    out = df.copy()
    values = df[target].to_numpy(copy=True)
    if pd.api.types.is_float_dtype(df[target].dtype):
        values[rows] = values[np.roll(rows, 1)]
    else:
        codes, classes = pd.factorize(df[target], sort=True)
        shift = rng.integers(1, max(len(classes), 2), size=len(rows))
        values[rows] = np.asarray(classes)[(codes[rows] + shift) % len(classes)]
    out[target] = values
    return out


def with_random_labels(df: pd.DataFrame, target: str, seed: int = 0) -> pd.DataFrame:
    """Shuffle the target, so the features say nothing about it."""
    rng = child_generator(seed, "synth:with_random_labels")
    out = df.copy()
    out[target] = df[target].to_numpy()[rng.permutation(len(df))]
    return out


def _as_numbers(column: pd.Series[Any]) -> Floats:
    if pd.api.types.is_numeric_dtype(column.dtype):
        return column.to_numpy(dtype=np.float64)
    codes = pd.factorize(column, sort=True)[0].astype(np.float64)
    return np.where(codes < 0, np.nan, codes)


def _later(phase: int) -> NoReturn:
    raise NotImplementedError(f"planned for Phase {phase} (SPEC-00 4.10)")


# Phase 3


def with_hole(
    df: pd.DataFrame, cols: Sequence[str], center: Sequence[float], radius: float, seed: int = 0
) -> pd.DataFrame:
    """An empty region inside the data: drop every row closer than ``radius`` to ``center``.

    The distance is measured in ``cols`` only, in the units of the data. With two of five columns
    the hole is a tube through the other three. Nothing is random, so ``seed`` has no effect.
    """
    if len(cols) != len(center) or not cols:
        raise ValueError("cols and center need the same length, and at least one column")
    if radius < 0:
        raise ValueError(f"radius must not be negative, not {radius}")
    offsets = np.column_stack([_as_numbers(df[c]) for c in cols]) - np.asarray(center, float)
    inside = np.sqrt((offsets**2).sum(axis=1)) < radius
    kept: pd.DataFrame = df.loc[~inside].reset_index(drop=True)
    return kept


CLUSTER_WIDTH = 0.05
"""Spread of a planted cluster, as a share of each column's standard deviation."""


def with_cluster(
    df: pd.DataFrame, cols: Sequence[str], center: Sequence[float], share: float, seed: int = 0
) -> pd.DataFrame:
    """An over-dense region: move ``round(share * rows)`` rows to a tight pile around ``center``.

    Only ``cols`` change. The pile is 5% as wide as each column's own spread.
    """
    if len(cols) != len(center) or not cols:
        raise ValueError("cols and center need the same length, and at least one column")
    _check_rate(share)
    rng = child_generator(seed, "synth:with_cluster")
    rows = np.sort(rng.choice(len(df), size=round(share * len(df)), replace=False))
    out = df.copy()
    for name, middle in zip(cols, center, strict=True):
        values = _as_numbers(df[name]).copy()
        width = CLUSTER_WIDTH * float(np.nanstd(values))
        values[rows] = middle + width * rng.standard_normal(len(rows))
        out[name] = values
    return out


# Phase 4


def with_redundant(df: pd.DataFrame, n: int, noise: float = 0.01, seed: int = 0) -> pd.DataFrame:
    """Near-copies of existing columns: ``n`` new columns ``redundant_0, redundant_1, ...``.

    Each is a numeric column of ``df``, taken in turn, plus normal noise of ``noise`` times that
    column's standard deviation. The target column is never copied.
    """
    if n < 0 or noise < 0:
        raise ValueError("n and noise must not be negative")
    sources = [
        name
        for name in df.columns
        if name != TARGET and pd.api.types.is_numeric_dtype(df[name].dtype)
    ]
    if n and not sources:
        raise ValueError("with_redundant needs at least one numeric column to copy")
    rng = child_generator(seed, "synth:with_redundant")
    out = df.copy()
    for i in range(n):
        values = df[sources[i % len(sources)]].to_numpy(dtype=np.float64)
        spread = float(np.nanstd(values))
        out[f"redundant_{i}"] = values + noise * spread * rng.standard_normal(len(df))
    return out


def with_noise_features(df: pd.DataFrame, n: int, seed: int = 0) -> pd.DataFrame:
    """Pure noise columns: ``n`` new columns ``noise_0, noise_1, ...`` of standard normals that
    have nothing to do with any other column."""
    if n < 0:
        raise ValueError("n must not be negative")
    rng = child_generator(seed, "synth:with_noise_features")
    out = df.copy()
    for i in range(n):
        out[f"noise_{i}"] = rng.standard_normal(len(df))
    return out


# Phase 5. SPEC-00 gives these as "(...)": the parameters after the ones it names are ours.

TIME = "time"
SERIES = "y"
_SEASONS = {
    "min": (60,),
    "h": (24, 168),
    "D": (7, 365),
    "B": (5,),
    "W": (52,),
    "MS": (12,),
    "QS": (4,),
}
"""The seasons that ``make_series`` gives a frequency when none is asked for."""


def make_blobs_frame(
    n: int = 1000, n_features: int = 5, centers: int = 4, cluster_std: float = 0.5, seed: int = 0
) -> pd.DataFrame:
    """Clustered data: ``centers`` round groups of about equal size in columns ``x0, x1, ...``.

    The centres are drawn evenly from [-5, 5] in every feature and kept at least 4 apart, so
    that with the default spread the groups don't touch and with a spread of 3 they run into
    each other. ``cluster_std`` is the standard deviation of every group in every direction.
    """
    if centers < 1 or n < centers or n_features < 1:
        raise ValueError("needs at least one centre, one feature, and a row for each centre")
    rng = child_generator(seed, "synth:make_blobs_frame")
    middle: list[Floats] = []
    while len(middle) < centers:
        candidate = rng.uniform(-5.0, 5.0, n_features)
        tries = len(middle) * 200
        if all(np.linalg.norm(candidate - m) >= 4.0 for m in middle) or tries > 20_000:
            middle.append(candidate)
    member = np.arange(n) % centers
    points = np.asarray(middle)[member] + rng.normal(0.0, cluster_std, (n, n_features))
    frame = pd.DataFrame(points, columns=[f"x{i}" for i in range(n_features)])
    return frame.iloc[rng.permutation(n)].reset_index(drop=True)


def make_uniform_frame(n: int = 1000, n_features: int = 5, seed: int = 0) -> pd.DataFrame:
    """Data with no structure: every column is drawn evenly from [0, 1], each by itself."""
    rng = child_generator(seed, "synth:make_uniform_frame")
    return pd.DataFrame(rng.random((n, n_features)), columns=[f"x{i}" for i in range(n_features)])


def make_series(
    n: int,
    freq: str = "D",
    season: int | None = None,
    trend: float = 0.0,
    noise: float = 1.0,
    seed: int = 0,
    *,
    level: float = 100.0,
    amplitude: float = 10.0,
    start: str = "2020-01-01",
) -> pd.DataFrame:
    """A time series in columns ``time`` and ``y``.

    ``y`` is ``level``, plus ``trend`` for every step, plus one sine wave for each season, plus
    normal noise with standard deviation ``noise``. ``season`` is the length of the one season
    in steps, and 0 or 1 means none. With None the series gets the seasons that belong to the
    frequency: a week and a year for daily data, a day and a week for hourly data. The first
    wave has the height ``amplitude`` and each further one half of the one before.
    ``freq`` is a pandas frequency such as ``"D"`` or ``"MS"``, or ``"step"`` for the whole
    numbers 1, 2, 3 as the time.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    rng = child_generator(seed, "synth:make_series")
    steps = np.arange(n, dtype=np.float64)
    seasons = _SEASONS.get(freq, ()) if season is None else ((season,) if season > 1 else ())
    y = level + trend * steps + rng.normal(0.0, noise, n)
    for i, length in enumerate(seasons):
        y += amplitude / 2**i * np.sin(2.0 * np.pi * steps / length)
    when: Any = (
        np.arange(1, n + 1) if freq == "step" else pd.date_range(start, periods=n, freq=freq)
    )
    return pd.DataFrame({TIME: when, SERIES: y})


def with_ts_gaps(df: pd.DataFrame, share: float, seed: int = 0) -> pd.DataFrame:
    """Missing time steps: drop ``round(share * rows)`` rows, never the first or the last."""
    _check_rate(share)
    rng = child_generator(seed, "synth:with_ts_gaps")
    n_drop = min(round(share * len(df)), max(len(df) - 2, 0))
    drop = rng.choice(np.arange(1, max(len(df) - 1, 1)), size=n_drop, replace=False)
    return df.drop(index=df.index[drop]).reset_index(drop=True)


def with_breaks(
    df: pd.DataFrame, at: float = 0.9, seed: int = 0, *, target: str = SERIES, size: float = 4.0
) -> pd.DataFrame:
    """A sudden change of level: from the row at share ``at`` of the rows on, ``target`` is
    higher by ``size`` times the standard deviation of its step-to-step changes. The seed only
    picks whether the change is up or down."""
    if not 0.0 < at < 1.0:
        raise ValueError(f"at must be between 0 and 1, not {at}")
    rng = child_generator(seed, "synth:with_breaks")
    out = df.copy()
    values = out[target].to_numpy(dtype=np.float64, copy=True)
    spread = float(np.nanstd(np.diff(values))) or 1.0
    values[int(at * len(values)) :] += size * spread * (1.0 if rng.random() < 0.5 else -1.0)
    out[target] = values
    return out


def with_spikes(
    df: pd.DataFrame, n: int, size: float = 10.0, seed: int = 0, *, target: str = SERIES
) -> pd.DataFrame:
    """Unusual values: ``n`` rows of ``target``, picked at random, move up or down by ``size``
    times the standard deviation of its step-to-step changes."""
    if n < 0 or n > len(df):
        raise ValueError(f"n must be between 0 and the {len(df)} rows, not {n}")
    rng = child_generator(seed, "synth:with_spikes")
    out = df.copy()
    values = out[target].to_numpy(dtype=np.float64, copy=True)
    spread = float(np.nanstd(np.diff(values))) or 1.0
    rows = rng.choice(len(values), size=n, replace=False)
    values[rows] += size * spread * rng.choice([-1.0, 1.0], size=n)
    out[target] = values
    return out


def make_mixed_frame(
    n: int = 600,
    centers: int = 4,
    signal: str = "both",
    seed: int = 0,
    *,
    purity: float = 0.8,
    number_scales: Sequence[float] = (1.0, 1.0, 1.0),
) -> pd.DataFrame:
    """Clustered data with numbers and categories: three number columns ``n0..n2`` and three
    category columns ``c0..c2``, in ``centers`` groups of equal size (2 to 4).

    ``signal`` says where the groups show: ``both``, ``numbers`` (the categories are noise with
    3, 5 and 20 values) or ``categories`` (the numbers are noise). A category column that
    carries the groups names the group of a row with probability ``purity`` and a random value
    otherwise. ``number_scales`` multiplies the number columns, to put them on unlike scales.
    The column ``group`` holds the answer: drop it before a survey."""
    if not 2 <= centers <= 4:
        raise ValueError(f"centers must be 2, 3 or 4, not {centers}")
    if signal not in ("both", "numbers", "categories"):
        raise ValueError(f"signal must be both, numbers or categories, not {signal!r}")
    _check_rate(purity)
    rng = child_generator(seed, "synth:make_mixed_frame")
    group = np.arange(n) % centers
    corners = np.array([[0, 0, 0], [4, 0, 4], [0, 4, 4], [4, 4, 0]], dtype=np.float64)
    numbers = rng.normal(0.0, 1.0, (n, 3))
    if signal != "categories":
        numbers += corners[group]
    data: dict[str, Any] = {f"n{i}": numbers[:, i] * scale for i, scale in enumerate(number_scales)}
    for i, levels in enumerate((3, 5, 20)):
        if signal == "numbers":
            codes = rng.integers(0, levels, n)
        else:
            codes = np.where(rng.random(n) < purity, group, rng.integers(0, centers, n))
        data[f"c{i}"] = [f"v{code}" for code in codes]
    data["group"] = group
    frame = pd.DataFrame(data)
    return frame.iloc[rng.permutation(n)].reset_index(drop=True)


# Phase 6. SPEC-00 gives these as "(...)", so their parameters are provisional.


def make_corpus(
    n: int, topics: Mapping[str, Sequence[str]] | int = 5, seed: int = 0
) -> pd.DataFrame:
    """Text records."""
    _later(6)


def with_near_dups(
    df: pd.DataFrame, share: float, edit_rate: float = 0.05, seed: int = 0
) -> pd.DataFrame:
    """Records copied with small edits."""
    _later(6)


def with_pii(df: pd.DataFrame, share: float, seed: int = 0) -> pd.DataFrame:
    """Planted fake personal data."""
    _later(6)


def with_boilerplate(df: pd.DataFrame, share: float, seed: int = 0) -> pd.DataFrame:
    """The same header or footer on many records."""
    _later(6)
