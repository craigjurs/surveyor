---
spec_id: SPEC-05
title: Clustering readiness and time series forecasting readiness
version: 1.1.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2, SPEC-03@^1, SPEC-04@^1]
last_updated: 2026-12-12
---

# SPEC-05 Unsupervised and time series

## 1. Purpose

Add the two remaining tabular task families:
- **Clustering and representation**: is there real group structure, and is it stable?
- **Forecasting**: is the series regular, long enough, forecastable, and free of time leakage?

The build agent should load the `time-series-forecasting` skill before the time series part.

## 2. Scope

**In scope:** three clustering checks, nine time series checks, panel (many series) support,
time-aware cross-validation for SPEC-02 checks.

**Out of scope:** fitting production forecasting models; anomaly-detection task type (future).

## 3. Requirements

### Clustering

- **R-05.1** Checks `cluster.tendency`, `cluster.structure`, `cluster.stability` implemented per
  4.1. They use the SPEC-03 coverage space (`cache_keys.COVERAGE_SPACE`) as their input matrix
  when all features are numeric, and the first `k90` FAMD components (SPEC-04) when categorical
  features exist.
- **R-05.2** Clustering checks run for tasks `clustering` and `representation` only. Their
  category is `information` (group structure is information the data carries), so they are
  weighted by the `information` weight in those rubrics.

### Time series

- **R-05.10** Forecasting requires `target`, `time`, and `horizon`. `groups` (series ID columns)
  is optional; when present the data is a panel.
- **R-05.11** Frequency is inferred per 4.2 when `frequency` is not given, and recorded.
- **R-05.12** Season length `m` is derived per 4.2 and recorded; users can override with
  `[timeseries] season_length`.
- **R-05.13** Checks in 4.3 implemented. Checks needing statsmodels SKIP with the `ts` extra hint.
- **R-05.14** Panels: per-series checks run on up to `max_series` (200) series: all series if
  fewer, else the 100 longest plus 100 sampled at random (seeded). Per-series results are
  aggregated per 4.4.
- **R-05.20** When the task has a `time` column (forecasting, or any task where the user sets
  `time`), SPEC-02 model-based checks (`target.leakage`, `target.signal`,
  `target.learning_curve`) switch to `TimeSeriesSplit`-style forward chaining with a gap equal to
  `horizon` (or 0 if no horizon). This changes those checks' behaviour, so each moves to v1.1.0
  (MINOR: default behaviour without a time column is unchanged).

## 4. Design and algorithms

### 4.1 Clustering checks

Input matrix `X` (n ≤ 20,000 rows from the coverage sample).

#### cluster.tendency (v1.0.0)

Hopkins statistic with Sobol probes (deterministic, ties to SPEC-03):
- `m = min(500, ceil(0.1 n))`.
- Probes: first `m` points of a scrambled Sobol sequence in the bounding box of `X`; keep only
  probes inside the SPEC-03 support envelope, topping up from further Sobol points until `m`.
- `u_i` = distance from probe i to its nearest data point; `w_i` = distance from a randomly
  chosen data point (m of them, without replacement) to its nearest other data point.
- `H = Σ u_i^d / (Σ u_i^d + Σ w_i^d)` with `d` the dimension (the power form reduces bias in
  higher dimensions; Lawson and Jurs 1990). Repeat 10 times (different data subsets and Sobol
  skips), report mean and std.
- `H ≈ 0.5`: no more clustered than random; `H → 1`: clustered.

Score: `ramp(H_mean, good=0.75, bad=0.55)`.

#### cluster.structure (v1.0.0)

For `k = 2..10`:
- `KMeans(n_clusters=k, n_init=10, random_state=...)` on up to 20,000 rows; silhouette score on a
  5,000-row subsample.
- Gap statistic (Tibshirani et al. 2001) with B = 10 reference sets drawn uniformly inside the
  support envelope (rejection sampling), `log(W_k)` from KMeans inertia. Choose the smallest k
  with `Gap(k) ≥ Gap(k+1) − s_{k+1}`. Also compute Gap(1) so "no clusters" (k = 1) is possible.
- `GaussianMixture(k, covariance_type="full", n_init=2)` BIC for k = 1..10 as a cross-check.

Metrics: `k_gap`, `best_silhouette`, `k_silhouette`, `k_bic`, per-k tables.

Score: if `k_gap == 1` → `min(0.4, s)`; else `s`, where
`s = ramp(best_silhouette, good=0.50, bad=0.15)`. Summary names k and whether the three methods
agree (agreement raises confidence: 1.0 if all three equal, 0.75 if two equal, 0.5 otherwise).

#### cluster.stability (v1.0.0)

At `k* = k_gap` (or `k_silhouette` if `k_gap == 1`): B = 10 pairs of bootstrap subsamples (80%
of rows each). Cluster each, compute Adjusted Rand Index on the rows the two samples share. Mean
ARI.

Score: `ramp(mean_ari, good=0.80, bad=0.40)`.

### 4.2 Time handling

- Parse the time column with `pd.to_datetime(errors="coerce", utc=False)`; rows that fail are
  counted and dropped from time series checks. Integer time indexes (1, 2, 3...) are allowed with
  frequency `"step"`.
- Per series (or the whole frame if no groups): sort by time.
- **Frequency inference:** `pd.infer_freq` on the sorted unique timestamps of the longest series;
  if None, use the modal difference between consecutive timestamps, mapped to the nearest pandas
  alias (`min`, `h`, `D`, `W`, `MS`/`ME`, `QS`/`QE`, `YS`/`YE`) when within 10%; else record the
  modal difference as a `Timedelta` and mark `irregular_frequency=True`.
- **Season length `m`:** `{min: 60 (and 1440), h: 24 (and 168), D: 7 (and 365), B: 5, W: 52,
  M: 12, Q: 4, Y: 1, step: detected}`. The first value is the primary season. "Detected" means
  the lag in 2..n/3 with the highest ACF peak above the 95% white-noise band, if any; else 1.
- Aggregation for duplicate timestamps (same series, same time) is not done silently: it is
  reported by `ts.index_integrity`, and later checks use the mean of duplicates.

### 4.3 Time series checks

Category `temporal`, `applies_to = {forecasting}`, `requires = {"target", "time"}`.

#### ts.index_integrity (v1.0.0) — blocking

Metrics: `unparseable_rate`, `duplicate_timestamp_rate` (rows sharing series+time with another
row), `irregular_rate` (share of consecutive differences ≠ inferred step, ignoring gaps that are
exact multiples of the step), `dst_suspect` (timezone-naive hourly data with exactly one missing
and one duplicated hour on the same dates each year).

FAIL (blocking) if `unparseable_rate > 0.20` or fewer than 10 valid timestamps.
Otherwise score: `blend([(ramp(duplicate_timestamp_rate, 0.0, 0.05), 0.5),
(ramp(irregular_rate, 0.01, 0.20), 0.5)])`.

#### ts.gaps (v1.0.0)

Expected timestamps from min to max at the inferred frequency vs observed (with a non-missing
target). Metrics: `missing_period_share`, `longest_gap_periods`, `n_gaps`, `gap_table` (top 10:
start, end, length).

Score: `worst(ramp(missing_period_share, 0.01, 0.20), ramp(longest_gap_periods / m, 0.25, 2.0))`.

#### ts.history (v1.0.0)

Per series: `n_obs`, `complete_seasons = n_obs / m`, `backtest_folds = floor((n_obs −
min_train) / h)` with `min_train = max(2m, 3h, 30)`, `history_to_horizon = n_obs / h`.

Score per series: `blend([(ramp(complete_seasons, good=3, bad=1), 0.35),
(ramp(backtest_folds, good=5, bad=1), 0.35), (ramp(history_to_horizon, good=10, bad=3), 0.30)])`.
If `m == 1`, drop the seasons term and renormalise.

Panels also report `cold_start_share` = share of series with `n_obs < min_train`.

#### ts.forecastability (v1.0.0)

Spectral entropy (Goerg 2013): on the series after linear interpolation of gaps ≤ m and with the
mean removed, Welch periodogram (`scipy.signal.welch`, `nperseg=min(256, n)`), normalise to a
distribution `p_f` over frequencies, `H_s = −Σ p_f log p_f / log(F)`. 1 is white noise
(unforecastable), near 0 is a pure tone.

Also report: ACF at lags 1 and m with Ljung–Box p-value at lag `min(2m, n/5)` (statsmodels if
available; else computed directly with numpy).

Score: `ramp(H_s, good=0.60, bad=0.95)`. Summary: "Spectral entropy 0.92: close to noise; even a
good model may not beat a naive forecast."

#### ts.seasonality_trend (v1.0.0) — INFO, needs `ts` extra

STL (`statsmodels.tsa.seasonal.STL(period=m, robust=True)`) when `n_obs ≥ 2m` and `m > 1`.
Strengths (Wang, Smith and Hyndman 2006): `F_T = max(0, 1 − Var(R) / Var(T + R))`,
`F_S = max(0, 1 − Var(R) / Var(S + R))`. Stationarity: ADF (`autolag="AIC"`) and KPSS
(`regression="c"`, `nlags="auto"`); interpret with the standard four-way table (both stationary;
both non-stationary → difference; ADF stationary + KPSS not → difference-stationary unclear,
report; ADF not + KPSS stationary → trend-stationary). Suggested differencing order from repeated
KPSS (max 2).

INFO only (score None). Recommendations feed modelling choices (seasonal models when
`F_S > 0.6`, etc.).

#### ts.baseline_backtest (v1.0.0)

Rolling-origin backtest with horizon `h`, step `h`, last `min(5, backtest_folds)` folds.
Models: naive (last value), seasonal naive (value one season ago; skipped if `m == 1`), and drift.
Metric: MASE with the in-sample seasonal-naive (or naive if `m == 1`) scale on each fold's
training part.

Metrics per model: mean MASE and std across folds; `best_baseline`, `best_mase`.

Score: `ramp(best_mase, good=0.8, bad=1.5)`, confidence 0.75. Rationale: if even the best simple
baseline errs badly relative to in-sample naive error, the series is hard. Skipped if fewer than
2 folds are possible (and `ts.history` already penalises that).

#### ts.intermittency (v1.0.0) — INFO for continuous series, scored for count-like series

Applies when the target is non-negative. `zero_share`; ADI = mean interval between non-zero
demands; `CV²` of non-zero sizes. Syntetos–Boylan class: smooth (ADI < 1.32, CV² < 0.49),
intermittent (ADI ≥ 1.32, CV² < 0.49), erratic (ADI < 1.32, CV² ≥ 0.49), lumpy (both high).

Scored only when `zero_share > 0.3`: `ramp(zero_share, good=0.3, bad=0.9)`; else INFO.
Recommendations: Croston / SBA / TSB, Tweedie or Poisson losses, aggregating to a coarser
frequency.

#### ts.structural_breaks (v1.0.0)

Binary segmentation for changes in mean on the deseasonalised series (STL remainder + trend if
statsmodels available; else the series minus a centred moving average of length m).
- Cost: sum of squared deviations from segment mean. Split where the cost reduction is largest;
  accept if reduction > `penalty = 2 × σ̂² × log(n)` (BIC-style; σ̂² from the MAD of first
  differences: `σ̂ = 1.4826 × MAD(diff) / sqrt(2)`). Minimum segment length `max(m, 10)`.
  Up to 5 breaks.
- `last_regime_share` = share of history after the last break; `last_regime_seasons` = its length
  in seasons.

Score: `ramp(last_regime_seasons, good=3, bad=1)` if any break, else 1.0. Summary lists break
dates.

#### ts.exogenous_leakage (v1.0.0) — blocking

Applies when there are feature columns besides time, groups and target.
For each numeric exogenous column `x` (cap 100):
- same-time predictive power: single-feature check from `target.leakage` (time-aware CV per
  R-05.20). `leak` if out-of-fold R² ≥ 0.98 (forecasting targets are numeric).
- lead/lag: cross-correlation of first differences of `x` and `y` for lags −m..m. If the peak
  absolute correlation is at a **negative** lag (x moves after y) and exceeds 0.5, flag
  `responds_to_target`.
- availability: the user can declare known-in-advance columns in `[timeseries] known_future =
  [...]`; other columns get a reminder that their future values must be forecast too.

Score: 0.0 and blocking FAIL if any `leak`; else `ramp(n_responds, good=0, bad=3)`.

### 4.4 Panel aggregation

For each per-series check, compute the score per series, then:
`check score = 0.5 × median + 0.5 × 10th percentile` (so a weak tail of series pulls the score
down). Evidence includes the distribution (min, p10, median, p90, max), the 10 worst series IDs
(IDs are identifiers, allowed only as hashed short codes unless the user sets
`privacy.show_series_ids = true`).

## 5. Configuration

```toml
[clustering]
k_max = 10
bootstrap = 10

[timeseries]
season_length = 0          # 0 = infer
max_series = 200
known_future = []
backtest_folds = 5
```

## 6. Evidence and output schema

As listed. `report.task.frequency` and a new `report.task.season_length` are filled
(additive; report schema 1.3).

## 7. Tests

Clustering:
- `make_blobs_frame(centers=4, cluster_std=0.5)` → H ≥ 0.8, `k_gap == 4` in ≥ 4 of 5 seeds,
  stability ARI ≥ 0.8.
- `make_uniform_frame` → H in [0.4, 0.6], `k_gap == 1`, structure score ≤ 0.4.
- Ladder: blob std 0.3 → 3.0 (structure score monotone decreasing).

Time series (`make_series`):
- Clean daily series, 3 years, weekly + yearly seasonality → no FAIL; `ts.history` ≥ 0.8;
  frequency `D`, m = 7.
- `with_ts_gaps(share=0.2)` → `ts.gaps` ≤ 0.5.
- 40 observations, h = 14, m = 7 → `ts.history` ≤ 0.5.
- White noise → `ts.forecastability` ≤ 0.3; pure sine + small noise → ≥ 0.8.
- Random walk → ADF/KPSS say difference.
- `with_breaks` (mean shift at 90% of history) → break detected within ±5% of the true position
  in ≥ 4 of 5 seeds; `ts.structural_breaks` ≤ 0.5.
- Intermittent: Poisson(0.2) counts → class intermittent or lumpy.
- Exogenous copy of `y` → blocking FAIL; `x_t = y_{t−1}`-style lagged copy is allowed
  (a legitimate lag feature) but `x_t = y_{t+1}` is flagged.
- Duplicate timestamps 10% → `ts.index_integrity` ≤ 0.5.
- Panel: 50 series, 10 of them very short → `cold_start_share = 0.2` and the 10th-percentile
  rule lowers `ts.history`.
- R-05.20: with a time column, `target.signal` uses forward-chaining folds (assert splitter type
  and that no validation timestamp precedes any training timestamp in a fold).

## 8. Calibration additions

Time series entries (offline: statsmodels bundled datasets; synthetic): `co2` (weekly, strong
season: expect GO/CAUTION), `sunspots` (annual, long cycle), `macrodata` realgdp (quarterly),
synthetic white noise (expect `ts.forecastability` FAIL and overall ≤ CAUTION), random walk,
short series (expect NO-GO or CAUTION via history). Clustering: `iris` without target as
`clustering` (expect k between 2 and 3), uniform noise (expect low).

## 9. Concept docs to write

`hopkins-statistic.md`, `gap-statistic.md`, `silhouette.md`, `cluster-stability.md`,
`frequency-and-seasonality.md`, `stl-decomposition.md`, `stationarity-adf-kpss.md`,
`spectral-entropy.md`, `mase-and-baselines.md`, `rolling-origin-backtest.md`,
`intermittent-demand.md`, `structural-breaks.md`, `time-leakage.md`.

## 10. Acceptance criteria

- [ ] All checks implemented; panel aggregation works.
- [ ] Section 7 tests pass.
- [ ] SPEC-02 checks bumped to v1.1.0 with forward-chaining CV when a time column is set.
- [ ] Review packet includes reports for `co2` and white noise side by side.

## 11. Open questions

- Hierarchical forecasting coherence checks (do series sum correctly to totals?) are a possible
  future check.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-17): report schema number is 1.3 (proposal 0006).
