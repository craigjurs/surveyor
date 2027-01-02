---
spec_id: SPEC-05
title: Clustering readiness and time series forecasting readiness
version: 1.2.1
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2, SPEC-03@^1, SPEC-04@^1]
last_updated: 2026-12-30
---

# SPEC-05 Unsupervised and time series

## 1. Purpose

Add the two remaining tabular task families:
- **Clustering and representation**: is there real group structure, and is it stable?
- **Forecasting**: is the series regular, long enough, forecastable, and free of time leakage?

The build agent should load the `time-series-forecasting` skill before the time series part.

## 2. Scope

**In scope:** three clustering checks, ten time series checks, panel (many series) support,
time-aware cross-validation for SPEC-02 checks.

**Out of scope:** fitting production forecasting models; anomaly-detection task type (future).

## 3. Requirements

### Clustering

- **R-05.1** Checks `cluster.tendency`, `cluster.structure`, `cluster.stability` implemented per
  4.1. They use the SPEC-03 coverage space (`cache_keys.COVERAGE_SPACE`) as their input matrix
  when no categorical feature can be used, and otherwise the points that
  `[clustering] mixed_distance` gives (4.1).
- **R-05.2** Clustering checks run for tasks `clustering` and `representation` only. Their
  category is `information` (group structure is information the data carries), so they are
  weighted by the `information` weight in those rubrics.

### Time series

- **R-05.10** Forecasting requires `target`, `time`, and `horizon`. `groups` (series ID columns)
  is optional; when present the data is a panel.
- **R-05.11** Frequency is inferred per 4.2 when `frequency` is not given, and recorded.
- **R-05.12** Season length `m` is derived per 4.2 and recorded; users can override with
  `[timeseries] season_length`.
- **R-05.13** Checks in 4.3 implemented. They use statsmodels, which is a core dependency
  (SPEC-00 R-00.4). The fallbacks stay in the code as a safety net for an installation where
  the import fails, and are not a supported way to run.
- **R-05.14** Panels: per-series checks run on up to `max_series` (200) series: all series if
  fewer, else the 100 longest plus 100 sampled at random (seeded). Per-series results are
  aggregated per 4.4.
- **R-05.20** When the task has a `time` column (forecasting, or any task where the user sets
  `time`), SPEC-02 model-based checks (`target.leakage`, `target.signal`,
  `target.learning_curve`) switch to `TimeSeriesSplit`-style forward chaining with a gap equal to
  `horizon` (or 0 if no horizon). This changes those checks' behaviour, so each gets a MINOR
  version step from where it stands (`target.signal` 2.1.0, `target.leakage` 2.2.0,
  `target.learning_curve` 2.2.0), and so does `info.target_information` (1.1.0), which reads
  the predictions of `target.signal`. Default behaviour without a time column is unchanged.

## 4. Design and algorithms

### 4.1 Clustering checks

Input matrix `X` (n ≤ 20,000 rows from the coverage sample).

**Matrix.** Without a categorical feature that can be used: the coverage space of SPEC-03. With
one, `[clustering] mixed_distance` picks how the distance between two rows is measured, and the
three checks run the same way on the points it gives:

- `famd` (default): the rows on the first `min(k90, coverage.max_dims)` directions of the FAMD
  matrix (SPEC-04), where `k90` is the number of directions that hold 90% of the variance.
- `kprototypes`: the standardised number columns next to the indicator columns of every
  category times `√(gamma / 2)`, so that the squared distance of two rows is the squared
  difference of their numbers plus `gamma` (default 0.5) for every category column in which
  they differ (Huang 1998). Then the directions that hold 90% of the variance, at most
  `coverage.max_dims`.
- `gower`: Gower's distance (1971) between every two of at most `gower_max_rows` (2,000) rows
  drawn at random: the mean over the columns of `|a − b| / range` for a number and of 0 or 1
  for a category. The rows become points by classical scaling of the square root of the
  distance, which is exact. Then the same cut of directions. The decomposition is checked, and
  a wrong one (SPEC-00 R-00.39) is an error.

The evidence names the distance under `matrix` and `mixed_distance`. These are the distances
of the two methods with k-means, the gap statistic, silhouette and stability on top, not the
k-prototypes or k-medoids algorithms.

#### cluster.tendency (v1.0.0)

Hopkins statistic with Sobol probes (deterministic, ties to SPEC-03):
- `m = min(500, ceil(0.1 n))`.
- Probes: first `m` points of a scrambled Sobol sequence in the bounding box of `X`; keep only
  probes inside the SPEC-03 support envelope, topping up from further Sobol points until `m`.
- `u_i` = distance from probe i to its nearest data point; `w_i` = distance from a randomly
  chosen data point (m of them, without replacement) to its nearest other data point.
- `H = Σ u_i^d / (Σ u_i^d + Σ w_i^d)` with `d` the dimension (the power form reduces bias in
  higher dimensions; Lawson and Jurs 1990). Repeat 10 times (different data subsets and Sobol
  skips), report mean and std. The `m` data rows are drawn from the rows inside the envelope.
- `H ≈ 0.5`: no more clustered than random; `H → 1`: clustered.

Score: `ramp(H_mean, good=0.75, bad=0.55)`.

#### cluster.structure (v1.0.0)

For `k = 2..10`:
- `KMeans(n_clusters=k, n_init=10, random_state=...)` on all rows of the matrix (up to
  20,000); silhouette score on a 5,000-row subsample.
- Gap statistic (Tibshirani et al. 2001) on 2,000 rows drawn from all rows, with B = 10
  reference sets of the same size drawn uniformly inside the support envelope (rejection
  sampling) and `n_init = 3` for the references, `log(W_k)` from KMeans inertia. Choose the
  smallest k with `Gap(k) ≥ Gap(k+1) − s_{k+1}`. Also compute Gap(1) so "no clusters" (k = 1)
  is possible.
- `GaussianMixture(k, covariance_type="full", n_init=2)` BIC for k = 1..10 on 5,000 rows, as a
  cross-check.

Metrics: `k_gap`, `best_silhouette`, `k_silhouette`, `k_bic`, per-k tables.

Score: if `k_gap == 1` → `min(0.4, s)`; else `s`, where
`s = ramp(best_silhouette, good=0.50, bad=0.15)`. Summary names k and whether the three methods
agree (agreement raises confidence: 1.0 if all three equal, 0.75 if two equal, 0.5 otherwise).

With `famd`, when a category column of the matrix has a value held by fewer than 10% of the
rows, the summary says that the count is less certain, the confidence is at most 0.5, the
columns are listed as `rare_value_columns`, and a second run with `kprototypes` is recommended.

Figure: the `k` groups of k-means (`k_gap`, or `k_silhouette` when the gap statistic finds one
group) on the two leading directions of the matrix. The plane is cut into 36 × 24 cells. A
cell is drawn when it holds at least `privacy.min_label_count` rows, in the colour of the
group most of them belong to and with a size that grows with their number. Groups are numbered
from the largest, and each number is written at the middle of its group. No single row is
drawn. Evidence adds `groups` (number and share of rows) and `map` (`variance_shown`,
`share_of_rows_drawn`).

#### cluster.stability (v1.0.0)

At `k* = k_gap` (or `k_silhouette` if `k_gap == 1`): B = 10 pairs of bootstrap subsamples (80%
of rows each), drawn from 10,000 rows. Cluster each, compute Adjusted Rand Index on the rows
the two samples share. Mean ARI.

Score: `ramp(mean_ari, good=0.80, bad=0.40)`. If `k_gap == 1`, the score is at most 0.4, as for
`cluster.structure`, and the summary says so.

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
  the lag in 2..n/3 with the highest ACF peak above the band `z / sqrt(n)`, where `z` is the
  normal quantile at `1 − 0.05 / (number of lags tried)`, so that the chance of any lag passing
  in white noise is at most 5%; else 1.
- For a frequency of `c` units, the table is scaled: of the seasons `{s: 3600 and 86400, min:
  1440 and 10080, h: 24 and 168}` those that `c` divides are kept and divided by `c`. Every 15
  minutes: 96 (a day) and 672 (a week). If none is left, `m = 1`. Other units keep their table
  entry. A step below one second, or one that fits no calendar unit, is recorded as a
  `Timedelta` with `irregular_frequency = True`.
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

#### ts.history (v1.1.0)

Per series: `n_obs`, `complete_seasons = n_obs / m`, `backtest_folds = floor((n_obs −
min_train) / h)` with `min_train = max(2m, 3h, 30)`, `history_to_horizon = n_obs / h`.

Score per series: `blend([(ramp(complete_seasons, good=3, bad=1), 0.35),
(ramp(backtest_folds, good=5, bad=1), 0.35), (ramp(history_to_horizon, good=10, bad=3), 0.30)])`.
If `m == 1`, drop the seasons term and renormalise. If `backtest_folds == 0`, the score of the
series is at most 0.20: no forecast can be tested on it, whatever its number of seasons. That
is below the 0.30 of SPEC-00 rule 7, so the verdict is not GO.

For this task, as for every task, `quality.duplicates` counts only rows that equal an earlier
row in every column (two rows are duplicates only if they are the same series at
the same time with the same values), and `quality.size` keeps its hard limit on rows and above
it returns INFO with the row count and points to `ts.history` (SPEC-01).

Panels also report `cold_start_share` = share of series with `n_obs < min_train`.

#### ts.forecastability (v1.1.0)

Spectral entropy (Goerg 2013): on the series after linear interpolation of gaps ≤ m and with the
mean removed, Welch periodogram (`scipy.signal.welch`, `nperseg=min(256, n)`), normalise to a
distribution `p_f` over frequencies, `H_s = −Σ p_f log p_f / log(F)`. 1 is white noise
(unforecastable), near 0 is a pure tone.

Also report: ACF at lags 1 and m with Ljung–Box p-value at lag `min(2m, n/5)` (statsmodels if
available; else computed directly with numpy).

**The random walk test.** With `z` the series without its season (as in
`ts.structural_breaks`), `q = min(max(horizon, 2), n // 10)`, `d` the first differences of `z`
and `mu` their mean: `variance_ratio = Var(z[t] − z[t−q] − q·mu) / (q · Var(d))` (Lo and
MacKinlay 1988, with their correction for overlap). The series is **walk-like** when
`|variance_ratio − 1| ≤ max(0.20, 2·se)`, with `se = sqrt(2(2q−1)(q−1) / (3q(n−1)))`.
`drift_share = (q·mu)² / ((q·mu)² + q·Var(d))` is the part of the movement over `q` steps that
the drift accounts for. For a walk-like series the entropy that is scored is
`max(H(y), H(Δy) × (1 − drift_share))`, where `Δy` are the first differences of the series
with its season left in. For any other series it is `H(y)`.

Score: `ramp(entropy_scored, good=0.60, bad=0.95)`. Summary: "Spectral entropy 0.92: close to
noise; even a good model may not beat a naive forecast." For a walk-like series the summary
says that the series behaves like a random walk, and the advice names the naive forecast.
Evidence adds `variance_ratio`, `variance_ratio_lag`, `walk_like`, `drift_share`,
`spectral_entropy_changes` and `entropy_scored`.

Figure, for a single series: the autocorrelation and the partial autocorrelation
(Durbin-Levinson), with the band `1.96 / √n` inside which a bar is noise.

#### ts.seasonality_trend (v1.0.0) — INFO

STL (`statsmodels.tsa.seasonal.STL(period=m, robust=True)`) when `n_obs ≥ 2m` and `m > 1`.
Strengths (Wang, Smith and Hyndman 2006): `F_T = max(0, 1 − Var(R) / Var(T + R))`,
`F_S = max(0, 1 − Var(R) / Var(S + R))`. Stationarity: ADF (`autolag="AIC"`) and KPSS
(`regression="c"`, `nlags="auto"`); interpret with the standard four-way table (both stationary;
both non-stationary → difference; ADF stationary + KPSS not → difference-stationary unclear,
report; ADF not + KPSS stationary → trend-stationary). Suggested differencing order from repeated
KPSS (max 2).

INFO only (score None). Recommendations feed modelling choices (seasonal models when
`F_S > 0.6`, etc.).

Figures, for a single series: the series with its STL trend, the seasonal pattern (the mean
seasonal effect of each place in the season), and the remainder.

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

Binary segmentation for changes in mean on the level of the series: the series without its
seasonal component and without its steady slope.
- Season: STL remainder + trend. If statsmodels can't be imported, the classical seasonal
  adjustment: a centred moving average of length `m` gives the level; the mean of
  `series − level` at each place in the season, centred on zero, gives the seasonal component;
  the check runs on `series − seasonal component`.
- Noise: `σ̂ = 1.4826 × MAD(y_t − y_{t−m}) / sqrt(2)` on the **original** series, with
  differences one season apart (first differences if `m = 1`). A seasonal pattern drops out of
  these differences, and a few jumps hardly move a median.
- Steady slope: the median of `(y_t − y_{t−L}) / L` with `L = n // 2`, taken out as a straight
  line before the search. A jump moves few of these differences. A trend moves all.
- Cost: sum of squared deviations from segment mean. Split where the cost reduction is largest;
  accept if reduction > `penalty = 2 × σ̂² × log(n)` (BIC-style). Minimum segment length
  `max(m, 10)`. Up to 5 breaks.
- Evidence adds `trend_removed_per_period`, `noise_from` and `season_removed_by` (`stl`,
  `classical`, or `none` for `m = 1`).
- `last_regime_share` = share of history after the last break; `last_regime_seasons` = its length
  in seasons.

Score: `ramp(last_regime_seasons, good=3, bad=1)` if any break, else 1.0. Summary lists break
dates.

#### ts.exogenous_leakage (v1.0.0) — blocking

Applies when there are feature columns besides time, groups and target.
For each numeric exogenous column `x` (cap 100):
- same-time strength: the larger of the out-of-fold R² of the single-feature model of
  `target.leakage` (folds in time order, R-05.20) and the squared rank correlation.
- lead and lag: the correlation of the first differences of `x` at time `t` and of `y` at time
  `t + k`, for `k` from `−m` to `m`. The peak is the `k` with the largest absolute
  correlation. Of equal peaks the one nearest 0 wins.

Flags, in this order:
- `known_future`: the user named the column in `[timeseries] known_future`. Exempt. Other
  columns get a reminder that their future values must be forecast too.
- `leak`: same-time strength ≥ 0.98, and the peak is at `k = 0` and above 0.5. The column
  holds the target of the same moment: its level and its changes.
- `ahead_of_target`: the peak is at `k > 0` and above 0.5. The column's changes show what the
  target does later.
- `lag_of_target`: the peak is at `k < 0` and above 0.5. Allowed, and listed.
- `tracks_level`: same-time strength ≥ 0.98 and none of the above. The column follows the
  level of the target and not its changes, as a calendar column does on a trend.

Score: 0.0 and blocking FAIL if any `leak`; else `ramp(n_flagged, good=0, bad=3)`, where
`n_flagged` counts `ahead_of_target` and `tracks_level`.

#### ts.outliers (v1.0.0)

Never blocking. For each series of at least `max(20, 2m)` observations that are not all equal:

1. Take the season out as in `ts.structural_breaks`.
2. `level` = the running median of that series over a centred window of `max(m, 7)` steps (at
   most a third of the series, made odd).
3. `sigma` = the larger of two estimates of the noise: `1.4826 × MAD / √2` of the first
   differences of the series without its season, and the same of the differences of the
   original series one season apart. If `sigma` is 0 (more than half of the steps are zero),
   the standard deviation of `rest` is used.
4. `rest` = series without season − `level`. A value is unusual when
   `|rest − median(rest)| > 4.72 × sigma`.

4.72 is Hyndman's rule in `tsoutliers` (3 interquartile ranges beyond the quartiles) written as
standard deviations of bell-shaped noise: `0.6745 + 3 × 1.349`.

`outlier_share` = unusual values / observations. Score of a series =
`ramp(outlier_share, good=0.005, bad=0.05)`. Panels as in 4.4.

Evidence: `outlier_share`, `n_outliers`, `n_points`, `n_above`, `n_below`, `recent_outliers`
(in the last `max(horizon, m)` steps), `largest_outlier_dates` (up to 5), `largest_size` (in
units of the limit), `noise_from`, `level_window`. Figure, for a single series: the series
with its unusual values marked.

A series longer than 400 points is drawn in every figure of this section as 400 stretches (the
mean of each, and for the remainder its value furthest from zero). Figures of the values are
drawn for a single series only, and `privacy.show_series_values` turns them off (SPEC-00
R-00.23).

### 4.4 Panel aggregation

For each per-series check, compute the score per series, then:
`check score = 0.5 × median + 0.5 × 10th percentile` (so a weak tail of series pulls the score
down). Evidence includes the distribution (min, p10, median, p90, max), the 10 worst series IDs
(IDs are identifiers, allowed only as hashed short codes unless the user sets
`privacy.show_series_ids = true`).

### 4.5 Coverage checks in a clustering task

`coverage.holes`, `coverage.density` and `coverage.pairwise` run and are reported, with weight
0 for the task `clustering`: they don't count in the category or the overall score and can't
hold a GO back. Empty space between groups is what the task looks for. `coverage.categorical`,
`coverage.stratified` and `coverage.reference` keep their weight. The task `representation` is
left as it is.

## 5. Configuration

```toml
[clustering]
k_max = 10
bootstrap = 10
mixed_distance = "famd"    # or "kprototypes", "gower": tables with categories (4.1)
gamma = 0.5                # kprototypes: cost of one category that differs
gower_max_rows = 2000

[timeseries]
season_length = 0          # 0 = infer
max_series = 200
known_future = []
backtest_folds = 5
```

## 6. Evidence and output schema

As listed. `report.task.frequency` is filled. Report schema 1.5 adds `task.season_length` and
`task.season_length_from` (`task`, `config`, `frequency` or `detected`). A report of an older
schema loads with both empty.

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
- 40 observations, h = 14, m = 7 → `ts.history` ≤ 0.2 (no test forecast fits), verdict not GO.
- Random walk → `walk_like`, `ts.forecastability` ≤ 0.3, verdict not GO. Noise around a line or
  a season → not `walk_like`.
- `with_spikes` (3, 15 and 60 spikes of 10 step sizes in 730 days) → `n_outliers` within 3 of
  the number planted; a clean seasonal series → `ts.outliers` 1.0.
- `make_mixed_frame` (4 groups in numbers and categories) → gap statistic and silhouette say 4.
- White noise → `ts.forecastability` ≤ 0.3; pure sine + small noise → ≥ 0.8.
- Random walk → ADF/KPSS say difference.
- `with_breaks` (mean shift at 90% of history) → break detected within ±5% of the true position
  in ≥ 4 of 5 seeds; `ts.structural_breaks` ≤ 0.5.
- Intermittent: Poisson(0.2) counts → class intermittent or lumpy.
- Exogenous copy of `y` → blocking FAIL; `x_t = y_{t−1}`-style lagged copy is allowed
  (a legitimate lag feature, `lag_of_target`) but `x_t = y_{t+1}` is flagged
  (`ahead_of_target`).
- Duplicate timestamps 10% → `ts.index_integrity` ≤ 0.5.
- Panel: 50 series, 10 of them very short → `cold_start_share = 0.2` and the 10th-percentile
  rule lowers `ts.history`.
- R-05.20: with a time column, `target.signal` uses forward-chaining folds (assert splitter type
  and that no validation timestamp precedes any training timestamp in a fold).

## 8. Calibration additions

Time series entries (offline: statsmodels bundled datasets; synthetic): `co2` (weekly, strong
season: expect GO/CAUTION), `sunspots` (annual, long cycle), `macrodata` realgdp (quarterly),
synthetic white noise (expect `ts.forecastability` FAIL and overall ≤ CAUTION), random walk
(expect CAUTION or NO-GO via forecastability), short series (expect NO-GO or CAUTION via
history), a weekly series clean and with 60 spikes (expect GO, and CAUTION via
`ts.outliers`). Clustering: `iris` without target as `clustering` (expect k between 2 and 3),
uniform noise (expect low), `mixed_groups` (four groups in numbers and categories: expect 4).

`data/reference/walmart` and `data/reference/tourism` are real hierarchies of series with a
written answer key (the Walmart total is shut on each 25 December, which `ts.outliers` names).

## 9. Concept docs to write

`hopkins-statistic.md`, `gap-statistic.md`, `silhouette.md`, `cluster-stability.md`,
`frequency-and-seasonality.md`, `stl-decomposition.md`, `stationarity-adf-kpss.md`,
`spectral-entropy.md`, `mase-and-baselines.md`, `rolling-origin-backtest.md`,
`intermittent-demand.md`, `structural-breaks.md`, `time-leakage.md`,
`time-series-outliers.md`, `mixed-data-distances.md`, `forecasting-good-practice.md`.

## 10. Acceptance criteria

- [ ] All checks implemented; panel aggregation works.
- [ ] Section 7 tests pass.
- [ ] SPEC-02 checks bumped by a MINOR step with forward-chaining CV when a time column is set.
- [ ] Review packet includes reports for `co2` and white noise side by side.

## 11. Open questions

- Hierarchical forecasting coherence checks (do series sum correctly to totals?) are a possible
  future check.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-17): report schema number is 1.3 (proposal 0006).
- 1.2.0 (2026-12-26): version steps of the checks that learn time order, and report schema 1.5
  (proposal 0036); the flags of `ts.exogenous_leakage` (0037); three coverage checks inform
  and don't count for clustering, section 4.5 (0038); `ts.structural_breaks` measures noise
  one season apart, removes a steady slope, and has a classical season removal (0039, 0040);
  season lengths for multiples of a unit and a stricter test for a detected season (0041);
  `quality.duplicates` and `quality.size` for a series (0042); where the clustering checks
  draw their rows, and a cap on stability (0043); `ts.history` 1.1.0 is at most 0.20 when no
  test forecast fits (0044); `ts.forecastability` 1.1.0 tests for a random walk (0045); a
  tenth check `ts.outliers` and figures (0047); `mixed_distance` for tables with categories
  (0048); statsmodels is a core dependency (0049).
- 1.2.1 (2026-12-30): `quality.duplicates` counts only rows equal in every column, for a
  series as for any table (0055).
