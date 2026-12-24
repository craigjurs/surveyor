---
proposal: 0045
title: A random walk is rated as an orderly series
affects: [SPEC-05@1.1.0, section 4.3 ts.forecastability and ts.baseline_backtest]
status: Proposed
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

**Not built.** This proposal records the finding and one possible change for a later decision.

## Proposed change (exact new text or formula)

For discussion, not for this phase:

> `ts.forecastability`: if `suggested_differences ≥ 1`, compute the spectral entropy on the
> differenced series as well and score the larger of the two.

A walk then scores as noise (its differences are noise). A series with a trend and a season
keeps its score, because its differences still hold the season.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR if accepted. Scores of wandering series would fall.

## Evidence (test output, calibration numbers, references)

Calibration entry `random_walk_series` (1,000 days, horizon 7): forecastability 1.00, baseline
backtest 1.00, verdict GO, `suggested_differences` 1.

Whether GO is wrong here is a matter of what the verdict promises. The data is clean, regular
and long. A model will not beat the naive forecast. The report says the first clearly and the
second only in a sentence.

## Alternatives considered

- Scale MASE by the one-step naive error always. That departs from the usual definition for
  seasonal data and would make the numbers disagree with other tools.
- Leave it and rely on the summary sentence and the concept page, which is the state now.
