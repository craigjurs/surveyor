---
proposal: 0045
title: A random walk is rated as an orderly series
affects: [SPEC-05@1.1.0, section 4.3 ts.forecastability and ts.baseline_backtest]
status: Accepted
date: 2026-12-24
---
## Problem

A random walk (each value is the last one plus noise) can't be forecast better than "tomorrow
equals today". Two checks rate it as an easy series all the same.

1. `ts.forecastability`: the slow wander puts nearly all of the spectrum into long waves, so
   the spectral entropy is low (0.42 on the calibration walk) and the score is 1.00.
2. `ts.baseline_backtest`: with a season length of 7, MASE divides by the error of a seasonal
   naive forecast, which for a walk is about `sqrt(7)` times the one-step error. The naive
   forecast 1 to 7 days ahead then gets a MASE near 0.7 (0.69 on the calibration walk, and 0.65
   for drift), below the 0.8 that scores 1.00.

The calibration walk gets GO with an overall score of 1.00. `ts.seasonality_trend` does say
"difference", and the summary of `ts.forecastability` adds a sentence when the entropy is low
and the lag-1 autocorrelation is 0.9 or more. Neither changes a score.

**Built on 2026-12-26**, after the owner accepted it ("build the fix! A random walk needs to be
understood for what it is"): `ts.forecastability` 1.1.0. The rule that was built is not the one
this proposal first held. The first rule is kept below under alternatives, with the reason.

## Proposed change (exact new text or formula)

> **ts.forecastability, the random walk test.** For each series, with `z` the series without its
> season (as in `ts.structural_breaks`), `q = min(max(horizon, 2), n // 10)`, `d` the first
> differences of `z` and `mu` their mean:
>
> `variance_ratio = Var(z[t] − z[t−q] − q·mu) / (q · Var(d))` (Lo and MacKinlay 1988, with
> their correction for overlap).
>
> The series is **walk-like** when `|variance_ratio − 1| ≤ max(0.20, 2·se)`, with
> `se = sqrt(2(2q−1)(q−1) / (3q(n−1)))`.
>
> `drift_share = (q·mu)² / ((q·mu)² + q·Var(d))`: the part of the movement over `q` steps
> that the drift accounts for.
>
> For a walk-like series the entropy that is scored is
> `max(H(y), H(Δy) × (1 − drift_share))`, where `Δy` are the first differences of the series
> with its season left in. For any other series it is `H(y)` as before.
>
> Evidence adds `variance_ratio`, `variance_ratio_lag`, `walk_like`, `drift_share`,
> `spectral_entropy_changes` and `entropy_scored`. The summary says that the series behaves
> like a random walk, and the advice names the naive forecast.

Why it works: in a walk the change over `q` steps has `q` times the variance of one step, so
the ratio is 1. Noise around a line or a season gives about `1/q`. The season is left in the
differences on purpose: a walk with a weekly pattern can be forecast as far as its pattern
goes, and its differences show that pattern. A drift is credited for the same reason.

0.20 is a starting value chosen by me.

## Evidence (test output, calibration numbers, references)

730 daily points, horizon 7, 4 seeds each (variance ratio, then the entropy that is scored):

| Series | Variance ratio | Walk-like | Entropy of values | Entropy scored | Score |
|---|---|---|---|---|---|
| Random walk | 0.91 to 1.12 | 4 of 4 | 0.23 to 0.34 | 0.95 to 0.97 | 0.00 |
| Walk with drift 0.2 a step | the same | 4 of 4 | 0.11 to 0.15 | 0.69 to 0.84 | 0.3 to 0.7 |
| Walk with drift 1.0 a step | the same | 4 of 4 | 0.05 | 0.11 to 0.13 | 1.00 |
| Walk plus weekly season | 0.94 to 1.23 | 3 of 4 | 0.34 to 0.41 | 0.34 to 0.41 | 1.00 |
| Line plus noise | 0.14 to 0.15 | 0 of 4 | 0.35 to 0.37 | unchanged | 1.00 |
| Weekly season plus noise, with or without a line | 0.17 to 0.21 | 0 of 4 | 0.28 to 0.34 | unchanged | 1.00 |
| Yearly season in daily data | 0.14 to 0.16 | 0 of 4 | 0.14 to 0.15 | unchanged | 1.00 |
| White noise | 0.14 to 0.15 | 0 of 4 | 0.97 to 0.98 | unchanged | 0.00 |
| AR(1) with 0.7 | 0.40 to 0.52 | 0 of 4 | 0.84 to 0.87 | unchanged | 0.2 to 0.3 |
| AR(1) with 0.95 | 0.78 to 1.01 | 3 of 4 | 0.47 to 0.64 | 0.97 to 0.98 | 0.00 |

AR(1) with 0.95 is scored as a walk in 3 of 4 runs. Over 7 steps it is nearly one: the naive
forecast is close to the best there is. The concept page says so.

Benchmark entries, before and after:

| Entry | Variance ratio | Before | After |
|---|---|---|---|
| random walk | 1.20 | GO 1.00 | CAUTION 0.89, `ts.forecastability` 0.00 |
| co2 | 0.14 | GO 0.936 | unchanged |
| sunspots | 0.63 | GO 0.943 | unchanged |
| realgdp | 1.93 (steps keep their direction) | GO 1.00 | unchanged |
| white noise, weekly, weekly with spikes | 0.07 to 0.19 | | unchanged |

Not changed: `ts.baseline_backtest` still gives the naive forecast on a walk a MASE near 0.7,
because MASE divides by the error of the seasonal naive forecast. With the forecastability
check at 0, the verdict is CAUTION all the same.

References: Lo and MacKinlay (1988), "Stock market prices do not follow random walks",
*Review of Financial Studies* 1. Goerg (2013), "Forecastable component analysis", ICML.

## Alternatives considered

- **The first form of this proposal: when KPSS says "difference", score the larger of the
  entropy of the values and of the differences.** Measured before building, and wrong: it
  rates every series with a steady trend as noise, because differencing removes the trend and
  leaves the noise. Line plus noise 0.91, a yearly season in daily data 0.92, co2 0.89, real
  GDP 0.88, each of which would have scored 0 or near it. KPSS can't tell a walk from noise
  around a line. The variance ratio can.
- **A unit root test with a trend (ADF).** It answers "is there a unit root", with low power on
  short series, and gives no number for how walk-like a series is over the horizon asked for.
- **Change MASE in `ts.baseline_backtest`.** MASE is a standard measure and other tools report
  the same number. Left as it is.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. `ts.forecastability` goes to 1.1.0. Scores of walk-like series fall, and no
other score changes.

