"""The numbers behind the time series checks (SPEC-05 4.3). Every function takes one series on
a regular grid without gaps, as ``panel.clean`` returns it."""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import signal
from scipy.stats import chi2

from surveyor.timeseries.timing import Floats, Ints, acf

WELCH_SEGMENT = 256
MAD_TO_SD = 1.4826
MAX_BREAKS = 5
MIN_SEGMENT = 10
ADI_CUT = 1.32
CV2_CUT = 0.49
STRONG = 0.6
"""A trend or season strength above this is called strong (SPEC-05 4.3)."""
MAX_DIFFERENCES = 2


# ---------------------------------------------------------------- forecastability


def spectral_entropy(y: Floats) -> float:
    """Goerg (2013): the entropy of the power spectrum as a share of its largest value. 1 is
    white noise, near 0 a pure tone. NaN for a series that does not vary."""
    if len(y) < 4:
        return float("nan")
    _, power = signal.welch(y - y.mean(), nperseg=min(WELCH_SEGMENT, len(y)))
    power = power[1:]  # the mean was removed, so frequency 0 holds nothing
    total = float(power.sum())
    if len(power) < 2 or total <= 0 or not math.isfinite(total):
        return float("nan")
    p = power / total
    p = p[p > 0]
    return float(-(p * np.log(p)).sum() / math.log(len(power)))


def ljung_box(y: Floats, lags: int) -> tuple[float, float]:
    """The Ljung-Box statistic over lags 1 to ``lags`` and its p-value. A small p-value says
    the series is not white noise."""
    n = len(y)
    lags = max(1, min(lags, n - 2))
    r = acf(y, lags)[1:]
    q = float(n * (n + 2) * (r**2 / (n - np.arange(1, len(r) + 1))).sum())
    return q, float(chi2.sf(q, len(r)))


# ---------------------------------------------------------------- seasons and trend


def season_means(y: Floats, m: int) -> Floats:
    """The classical seasonal component: the mean of each place in the season after a centred
    moving average of one season is taken out. All zero when ``m`` is 1 or the series is short."""
    n = len(y)
    if m < 2 or n < 2 * m:
        return np.zeros(n)
    sums = np.concatenate([[0.0], np.cumsum(y)])
    average = (sums[m:] - sums[:-m]) / m  # of y[i : i + m]
    trend = np.full(n, np.nan)
    if m % 2:
        trend[m // 2 : n - m // 2] = average
    else:  # an even season needs the mean of two neighbouring averages to stay centred
        trend[m // 2 : n - m // 2] = (average[:-1] + average[1:]) / 2
    apart = y - trend
    place = np.arange(n) % m
    means = np.array([np.nanmean(apart[place == k]) for k in range(m)])
    means = np.where(np.isfinite(means), means, 0.0)
    out: Floats = (means - means.mean())[place]
    return out


@dataclass(frozen=True)
class Decomposition:
    trend: Floats
    seasonal: Floats
    remainder: Floats
    method: str
    """``stl`` or ``classical``."""

    @property
    def trend_strength(self) -> float:
        """Wang, Smith and Hyndman (2006): 1 - Var(R) / Var(T + R), never below 0."""
        return _strength(self.remainder, self.trend + self.remainder)

    @property
    def seasonal_strength(self) -> float:
        return _strength(self.remainder, self.seasonal + self.remainder)

    @property
    def deseasonalised(self) -> Floats:
        out: Floats = self.trend + self.remainder
        return out


def _strength(remainder: Floats, both: Floats) -> float:
    spread = float(np.var(both))
    return max(0.0, 1.0 - float(np.var(remainder)) / spread) if spread > 0 else 0.0


def has_statsmodels() -> bool:
    try:
        import statsmodels.tsa.seasonal  # noqa: F401
    except ImportError:
        return False
    return True


def stl(y: Floats, m: int) -> Decomposition | None:
    """STL with a robust fit. None when statsmodels is not installed or the series is shorter
    than two seasons."""
    if m < 2 or len(y) < 2 * m or not has_statsmodels():
        return None
    from statsmodels.tsa.seasonal import STL

    fitted = STL(y, period=m, robust=True).fit()
    return Decomposition(
        np.asarray(fitted.trend), np.asarray(fitted.seasonal), np.asarray(fitted.resid), "stl"
    )


def without_season(y: Floats, m: int) -> tuple[Floats, str]:
    """The series with its season taken out, and how: ``stl``, ``classical`` or ``none``."""
    if m < 2 or len(y) < 2 * m:
        return y, "none"
    fitted = stl(y, m)
    if fitted is not None:
        return fitted.deseasonalised, "stl"
    return y - season_means(y, m), "classical"


WALK_BAND = 0.20
"""How far the variance ratio may be from 1 for a series to count as a random walk. The band is
wider for a short series: twice the standard error of the ratio (Lo and MacKinlay 1988)."""


def walk_reading(y: Floats, m: int, horizon: int) -> dict[str, Any]:
    """Does the series behave like a random walk over the horizon? (Proposal 0045.)

    In a random walk the change over ``q`` steps has ``q`` times the variance of the change
    over one step, so their ratio is 1. Noise around a line or around a season gives a ratio
    near ``1/q``, and a series whose steps keep their direction gives more than 1. The season
    and the mean step (the drift) are taken out first.

    ``drift_share`` is the part of the change over ``q`` steps that the drift accounts for.
    """
    z, _ = without_season(y, m)
    n = len(z)
    q = int(min(max(horizon, 2), max(2, n // 10)))
    steps = np.diff(z)
    out: dict[str, Any] = {"variance_ratio_lag": q}
    if n < 3 * q + 2 or len(steps) < 2:
        return {**out, "variance_ratio": None, "walk_like": False, "drift_share": 0.0}
    mu = float(steps.mean())
    one = float(((steps - mu) ** 2).sum() / (len(steps) - 1))
    if not one > 0 or not math.isfinite(one):
        return {**out, "variance_ratio": None, "walk_like": False, "drift_share": 0.0}
    far = z[q:] - z[:-q] - q * mu
    ratio = float((far**2).sum() / (q * (n - q) * (1 - q / n)) / one)
    error = math.sqrt(2 * (2 * q - 1) * (q - 1) / (3 * q * (n - 1)))
    return {
        **out,
        "variance_ratio": ratio,
        "walk_like": bool(abs(ratio - 1.0) <= max(2 * error, WALK_BAND)),
        "drift_share": float((q * mu) ** 2 / ((q * mu) ** 2 + q * one)),
    }


def stationarity(y: Floats) -> dict[str, Any]:
    """The ADF and KPSS tests at 5% and what the two say together. Needs statsmodels."""
    from statsmodels.tsa.stattools import adfuller, kpss

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # KPSS warns when its p-value is outside its table
        adf_p = float(adfuller(y, autolag="AIC")[1])
        kpss_p = float(kpss(y, regression="c", nlags="auto")[1])
    adf_stationary, kpss_stationary = adf_p < 0.05, kpss_p >= 0.05
    if adf_stationary and kpss_stationary:
        reading = "stationary"
    elif not adf_stationary and not kpss_stationary:
        reading = "difference"
    elif adf_stationary:
        reading = "unclear"  # ADF stationary, KPSS not: difference-stationary, not settled
    else:
        reading = "trend_stationary"
    return {"adf_p": adf_p, "kpss_p": kpss_p, "reading": reading}


def differences_needed(y: Floats) -> int:
    """How often the series must be differenced before KPSS takes it for stationary: 0 to 2."""
    from statsmodels.tsa.stattools import kpss

    for order in range(MAX_DIFFERENCES + 1):
        if len(y) < 8 or np.ptp(y) == 0:
            return order
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if float(kpss(y, regression="c", nlags="auto")[1]) >= 0.05:
                return order
        y = np.diff(y)
    return MAX_DIFFERENCES


# ---------------------------------------------------------------- baselines


def min_train(m: int, horizon: int) -> int:
    """The shortest history a backtest trains on (SPEC-05 4.3, ``ts.history``)."""
    return max(2 * m, 3 * horizon, 30)


def possible_folds(n: int, m: int, horizon: int) -> int:
    return max(0, (n - min_train(m, horizon)) // horizon)


def backtest(y: Floats, m: int, horizon: int, folds: int) -> dict[str, dict[str, float]]:
    """Rolling-origin backtest of the naive, seasonal naive and drift forecasts.

    The last ``folds`` origins, one horizon apart. The error of each fold is the MASE: the mean
    absolute error of the forecast over the mean absolute error of the seasonal naive forecast
    (naive when ``m`` is 1) one step ahead inside the training part. Returns the mean and the
    standard deviation of the MASE per model.
    """
    n = len(y)
    errors: dict[str, list[float]] = {"naive": [], "drift": []}
    if m > 1:
        errors["seasonal_naive"] = []
    steps = np.arange(1, horizon + 1)
    for fold in range(folds, 0, -1):
        origin = n - fold * horizon
        train, test = y[:origin], y[origin : origin + horizon]
        scale = float(np.abs(train[m:] - train[:-m]).mean())
        forecasts = {
            "naive": np.full(horizon, train[-1]),
            "drift": train[-1] + steps * (train[-1] - train[0]) / (len(train) - 1),
        }
        if m > 1:
            forecasts["seasonal_naive"] = train[origin - m + (steps - 1) % m]
        for model, forecast in forecasts.items():
            error = float(np.abs(test - forecast).mean())
            if scale > 0:
                errors[model].append(error / scale)
            else:  # a training part that repeats itself exactly
                errors[model].append(0.0 if error == 0 else math.inf)
    return {
        model: {"mase": float(np.mean(values)), "mase_std": float(np.std(values))}
        for model, values in errors.items()
    }


# ---------------------------------------------------------------- intermittent demand


def demand_class(y: Floats) -> dict[str, Any]:
    """Syntetos and Boylan: how often there is demand (ADI) and how much its size varies (CV²)."""
    nonzero = y[y != 0]
    zero_share = float(1 - len(nonzero) / len(y)) if len(y) else 0.0
    if not len(nonzero):
        return {"zero_share": zero_share, "adi": math.inf, "cv2": 0.0, "class": "no_demand"}
    adi = len(y) / len(nonzero)
    mean = float(nonzero.mean())
    cv2 = float((nonzero.std() / mean) ** 2) if mean else 0.0
    often, even = adi < ADI_CUT, cv2 < CV2_CUT
    name = (
        "smooth" if often and even else "erratic" if often else "intermittent" if even else "lumpy"
    )
    return {"zero_share": zero_share, "adi": float(adi), "cv2": cv2, "class": name}


# ---------------------------------------------------------------- breaks


def noise_variance(y: Floats, lag: int = 1) -> float:
    """The variance of the noise from the median absolute deviation of the differences at
    ``lag``, which a few jumps of the level hardly move. With the season length as the lag, a
    seasonal pattern drops out of the differences."""
    steps = y[lag:] - y[:-lag] if 0 < lag < len(y) else y[:0]
    if not len(steps):
        return 0.0
    mad = float(np.median(np.abs(steps - np.median(steps))))
    return (MAD_TO_SD * mad / math.sqrt(2)) ** 2


def steady_slope(y: Floats, lag: int = 1) -> float:
    """The average rise of the series per step: the median of the differences at ``lag``,
    divided by the lag. A season of that length and a few jumps of the level don't move it."""
    steps = y[lag:] - y[:-lag] if 0 < lag < len(y) else y[:0]
    return float(np.median(steps)) / lag if len(steps) else 0.0


def mean_breaks(
    y: Floats, min_length: int, variance: float | None = None, max_breaks: int = MAX_BREAKS
) -> list[int]:
    """Binary segmentation for changes of the mean.

    Splits the stretch whose split lowers the sum of squared deviations from the stretch means
    the most, as long as that gain is above ``2 * noise variance * log(n)``. Returns the first
    position of each new regime, in order.
    """
    n = len(y)
    if variance is None:
        variance = noise_variance(y)
    penalty = 2.0 * variance * math.log(max(n, 2))
    total = np.concatenate([[0.0], np.cumsum(y)])
    squares = np.concatenate([[0.0], np.cumsum(y * y)])

    def cost(a: Ints | int, b: Ints | int) -> Any:
        """Sum of squared deviations of y[a:b] from its mean."""
        length = np.maximum(np.asarray(b) - np.asarray(a), 1)
        return squares[b] - squares[a] - (total[b] - total[a]) ** 2 / length

    def best_split(a: int, b: int) -> tuple[float, int]:
        cuts = np.arange(a + min_length, b - min_length + 1)
        if not len(cuts):
            return 0.0, -1
        gains = cost(a, b) - cost(a, cuts) - cost(cuts, b)
        at = int(np.argmax(gains))
        return float(gains[at]), int(cuts[at])

    stretches = [(0, n)]
    found: list[int] = []
    while len(found) < max_breaks:
        gain, cut, where = max((*best_split(a, b), i) for i, (a, b) in enumerate(stretches))
        if cut < 0 or gain <= penalty:
            break
        a, b = stretches.pop(where)
        stretches += [(a, cut), (cut, b)]
        found.append(cut)
    return sorted(found)


# ---------------------------------------------------------------- lead and lag


def lag_profile(x: Floats, y: Floats, max_lag: int) -> Floats:
    """The correlation between the change of ``x`` at time ``t`` and the change of ``y`` at time
    ``t + k``, for ``k`` from ``-max_lag`` to ``max_lag``. NaN where it can't be computed.

    A peak at a positive ``k`` says that ``x`` moves first: it shows what ``y`` does later. A
    peak at a negative ``k`` says that ``x`` follows ``y``, as a lagged copy of it does.
    """
    both = np.isfinite(x) & np.isfinite(y)
    pair = both[1:] & both[:-1]
    dx = np.where(pair, np.diff(x), np.nan)
    dy = np.where(pair, np.diff(y), np.nan)
    out = np.full(2 * max_lag + 1, np.nan)
    for lag in range(-max_lag, max_lag + 1):
        if abs(lag) >= len(dx):
            continue
        a = dx[: len(dx) - lag] if lag >= 0 else dx[-lag:]
        b = dy[lag:] if lag >= 0 else dy[: len(dy) + lag]
        ok = np.isfinite(a) & np.isfinite(b)
        if ok.sum() < MIN_SEGMENT:
            continue
        a, b = a[ok] - a[ok].mean(), b[ok] - b[ok].mean()
        scale = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
        if scale > 0:
            out[lag + max_lag] = float((a * b).sum()) / scale
    return out


def peak_lag(profile: Floats) -> tuple[int, float]:
    """The lag with the largest absolute correlation, and that correlation. Of equal peaks the
    one nearest to lag 0 wins, and of those the negative one. ``(0, 0.0)`` without any."""
    max_lag = len(profile) // 2
    best, at = 0.0, 0
    for lag in sorted(range(-max_lag, max_lag + 1), key=lambda k: (abs(k), k)):
        r = profile[lag + max_lag]
        if np.isfinite(r) and abs(r) > abs(best) + 1e-9:
            best, at = float(r), lag
    return at, best


# ---------------------------------------------------------------- unusual values

OUTLIER_FENCE = 3.0
"""Hyndman's rule in ``tsoutliers``: a remainder further than 3 interquartile ranges beyond the
quartiles is unusual. For bell-shaped noise that is 4.7 standard deviations from the middle."""
FENCE_IN_SD = 0.6745 + OUTLIER_FENCE * 1.349


def unusual_values(y: Floats, m: int) -> dict[str, Any]:
    """Values that stand apart from their neighbours once season and level are taken out.

    The season goes out as in ``without_season``. The level is a running median over one season
    (at least 7 steps), which a single spike can't move. What is left is compared with the usual
    size of a step of the series: the median absolute change from one value to the next and
    from one season to the next, scaled to a standard deviation. A running median returns many
    of its own inputs, so the quartiles of what is left would read the noise as too small. When
    more than half of the steps are exactly zero, the standard deviation of what is left takes
    the place of the step size."""
    import pandas as pd

    level, method = without_season(y, m)
    window = min(max(m, 7), max(3, len(y) // 3)) | 1
    smooth = pd.Series(level).rolling(window, center=True, min_periods=1).median().to_numpy()
    rest = level - smooth
    # Taking the season out smooths the series a little, so the steps of ``level`` alone read
    # the noise as too small. The series one season apart has its full noise.
    sigma = math.sqrt(max(noise_variance(level), noise_variance(y, m) if m > 1 else 0.0))
    rule = "step size"
    if sigma <= 0:
        sigma, rule = float(rest.std()), "spread"
    middle = float(np.median(rest))
    reach = max(FENCE_IN_SD * sigma, 1e-300)
    above, below = rest > middle + reach, rest < middle - reach
    return {
        "positions": np.flatnonzero(above | below),
        "size": np.abs(rest - middle) / reach,
        "n_above": int(above.sum()),
        "n_below": int(below.sum()),
        "rule": rule,
        "season_removed_by": method,
        "window": int(window),
    }
