---
proposal: 0047
title: A check for unusual values in a series, and charts of the series and of the groups
affects: [SPEC-05@1.1.0, sections 4.1 and 4.3; SPEC-00@3.3.0, sections 4.9 and 6 (privacy)]
status: Accepted
date: 2026-12-26
---
## Problem

The owner asked for four things on 2026-12-26 that the spec does not hold:

1. **Unusual values (outliers) in a time series.** No check of section 4.3 counts them. A few
   spikes pull a model, its error measure and the simple forecasts it is compared with.
2. **A picture of the groups** in a clustering report, in two dimensions, with the groups
   numbered. The report had one chart, the gap statistic.
3. **A picture of the series** with its trend and its seasonal pattern (STL).
4. **The partial autocorrelation** next to the autocorrelation.

Two rules of SPEC-00 stand in the way of 2 and 3. Section 4.9 knows three kinds of figure with
one fixed shape of data. R-00.23 allows aggregates only in a report, and a drawing of a series
shows its values.

**Built**, as described below, so that the owner can see it before deciding.

## Proposed change (exact new text or formula)

### A tenth time series check, `ts.outliers`

> **ts.outliers** (category `temporal`, never blocking). For each series of at least
> `max(20, 2m)` observations that are not all equal:
>
> 1. Take the season out as in `ts.structural_breaks` (STL, or the classical season means
>    without statsmodels).
> 2. `level` = the running median of that series over a centred window of `max(m, 7)` steps (at
>    most a third of the series, made odd).
> 3. `sigma` = the larger of two estimates of the noise: `1.4826 × MAD / √2` of the first
>    differences of the series without its season, and the same of the differences of the
>    original series one season apart. If `sigma` is 0 (more than half of the steps are zero),
>    the standard deviation of `rest` is used.
> 4. `rest` = series without season − `level`. A value is unusual when
>    `|rest − median(rest)| > 4.72 × sigma`.
>
> `outlier_share` = unusual values / observations. Score of a series =
> `ramp(outlier_share, good=0.005, bad=0.05)`. Panels as in 4.4.
>
> Evidence: `outlier_share`, `n_outliers`, `n_points`, `n_above`, `n_below`,
> `recent_outliers` (in the last `max(horizon, m)` steps), `largest_outlier_dates` (up to 5),
> `largest_size` (in units of the limit), `noise_from`, `level_window`.

4.72 is Hyndman's rule in `tsoutliers` (3 interquartile ranges beyond the quartiles) written as
standard deviations of bell-shaped noise: `0.6745 + 3 × 1.349`. The quartiles of `rest`
themselves can't be used: a running median returns many of its own inputs, so `rest` is
squeezed around 0 and its quartiles read the noise as too small. Measured: with quartiles, a
clean seasonal series of 730 days had 25 values marked. With the step size it has 0 or 1.

`good = 0.005` and `bad = 0.05` are starting values chosen by me. They are for the owner and
calibration to confirm.

### Figures

> **cluster.structure** adds a scatter figure: the `k` groups of k-means (`k_gap`, or
> `k_silhouette` when the gap statistic finds one group) on the two leading directions of the
> clustering matrix. The plane is cut into 36 × 24 cells. A cell is drawn when it holds at
> least `privacy.min_label_count` rows, in the colour of the group most of them belong to and
> with a size that grows with their number. Groups are numbered from the largest, and each
> number is written at the middle of its group. No single row is drawn. Evidence adds
> `groups` (number and share of rows) and `map` (`variance_shown`, `share_of_rows_drawn`).
>
> **ts.seasonality_trend**, for a single series: the series with its STL trend, the seasonal
> pattern (the mean seasonal effect of each place in the season), and the remainder.
> **ts.forecastability**: the partial autocorrelation (Durbin-Levinson) next to the
> autocorrelation, and the band `1.96 / √n` inside which a bar is noise.
> **ts.outliers**: the series with its unusual values marked.
>
> A series longer than 400 points is drawn as 400 stretches (the mean of each, and for the
> remainder its value furthest from zero).

### SPEC-00 4.9: three optional keys of a figure

> `data["markers"] = false` draws lines without a dot on every point. A scatter series may
> carry `"size"`, one marker area for each point. `data["annotations"]` is a list of
> `{"x", "y", "text"}` written into the plot. A figure may have up to 10 series (was 8).

### SPEC-00 R-00.23: one named exception

> The figures of a single series show its values. `privacy.show_series_values` (default
> `true`) turns them off. Figures of the values are never drawn for a table of many series.

## Version impact (MAJOR / MINOR / PATCH and why)

- SPEC-05 MINOR: one new check, new figures and evidence keys.
- SPEC-00 MINOR: optional figure keys, one new setting, one exception to R-00.23.
- Rubric: no new line. `ts.outliers` takes the default weight of 1 in `temporal`, like the nine
  others. Every forecasting score changes a little, because the category is now the mean of
  ten checks.
- Report schema: unchanged (figures and evidence are free-form).

## Evidence (test output, calibration numbers, references)

False marks on series without planted spikes (share of points, 4 runs of 2,000 points each):

| Series | Marked |
|---|---|
| White noise, AR(1) 0.7, trend plus noise, Poisson counts | 0 |
| AR(1) 0.95, random walk | 0 to 0.1% |
| Heavy tails (Student t, 5 degrees) | 0.1 to 0.4% |
| Heavy tails (Student t, 3 degrees), lognormal | 0.6 to 1.0% |
| Sparse demand (90% zeros) | 0.7 to 1.6% |
| 12 clean seasonal series of 730 days | 1 value in all |

Planted spikes of 10 step sizes in those 12 seasonal series: 3, 15 and 60 planted, all found in
35 of 36 cases (once 2 of 3).

Benchmark, full run: 112 expectations pass, 0 fail.

| Entry | `ts.outliers` | Overall before | Overall now | Verdict |
|---|---|---|---|---|
| co2 | 1.00 | 0.926 | 0.936 | GO, unchanged |
| sunspots | 0.68 (6 of 309 years) | 0.977 | 0.943 | GO, unchanged |
| realgdp | 1.00 | 1.00 | 1.00 | GO, unchanged |
| white noise | 1.00 | 0.867 | 0.886 | CAUTION, unchanged |
| random walk | 1.00 | 1.00 | 1.00 | GO, unchanged |
| short series | 1.00 | 0.896 | 0.913 | GO, unchanged |
| weekly, clean (new) | 1.00 | | 0.953 | GO |
| weekly, 60 spikes in 730 days (new) | 0.00, 62 found | | 0.722 | CAUTION |

The sunspot cycle is 10 years in the report and between 9 and 14 in nature, so some peaks stand
out of the season that was taken out. The concept page names this under pitfalls.

References: Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition,
section 13.9. Chen and Liu (1993), *JASA* 88.

## Alternatives considered

- **STL remainder with the quartile rule, as `tsoutliers` does.** Gives no answer for a series
  without a season, and marks too many ordinary values. Measured on 2026-12-26 with statsmodels
  (now a requirement, so that is no longer a reason), averages of 12 series of 730 days:

  | | Built | Robust STL, periodic season | Robust STL, season window 11 (as R `mstl`) | Robust STL, default window 7 | Plain STL |
  |---|---|---|---|---|---|
  | Clean weekly season: false marks | 0.1 | 0.3 | 3.2 | 12.8 | 0.0 |
  | Heavy tails (t, 5 df): false marks | 2.2 | 6.9 | 17.5 | 35.2 | 0.8 |
  | Clean with a jump of level: false marks | 0.1 | 3.9 | 7.1 | 17.3 | 2.9 |
  | Random walk with a season: false marks | 0.0 | 1.5 | 8.3 | 23.8 | 0.0 |
  | 60 spikes of 10 sd: found | 98% | 100% | 100% | 99% | 50% |
  | 15 spikes of 6 sd: found | 83% | 98% | 99% | 97% | 51% |
  | Walmart total (1,941 days, 5 closed): marked | 7 | 80 | 134 | 169 | 18 |
  | Walmart, 30 series: marked / of 150 closed days found | 314 / 115 | 1,217 / 144 | 2,003 / 148 | 3,242 / 150 | 316 / 110 |

  The built rule misses more small spikes and marks far fewer ordinary days of real data.
- **Fold unusual values into `ts.structural_breaks`.** They are different faults with different
  fixes: a break changes which history to train on, a spike does not.
- **Draw every row on the map of the groups.** Clearer for small tables, and against R-00.23.
  Cells of at least 5 rows keep the rule.
- **Leave the series out of the report** and keep R-00.23 without exception. Then the STL chart
  the owner asked for can't exist. The setting gives the choice to the user.
- **Dates on the time axis.** The figure code draws numbers and labels. Steps with the first
  and last date in the axis title needed no new machinery.
