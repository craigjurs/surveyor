---
proposal: 0044
title: A series too short for one backtest should not get GO
affects: [SPEC-05@1.1.0, section 4.3 ts.history, and section 8]
status: Proposed
date: 2026-12-24
---
## Problem

Section 8 expects the short series to end at "NO-GO or CAUTION via history". The formula of
`ts.history` can't deliver that.

Take 40 daily observations, a season of 7 and a horizon of 14. The shortest training history
is `max(2 × 7, 3 × 14, 30) = 42`, so not one backtest fold is possible, and the history holds
fewer than 3 horizons. Two of the three terms are 0. The third, `complete_seasons = 5.7`, is at
its best, and with a weight of 0.35 it lifts the check to 0.35.

That fails the check, stays above the 0.30 that holds a GO back, and leaves the overall score at
0.90. The verdict is GO for a series on which no forecast can be tested even once. The same
happens with 21 observations.

**Not built.** The package follows the text. The calibration entry `short_series` asserts the
score of the check and the count of folds, and not the verdict.

## Proposed change (exact new text or formula)

> If `backtest_folds == 0`, the score of the series is at most 0.20: no forecast can be tested
> on it, whatever its number of seasons.

0.20 is below the 0.30 of SPEC-00 rule 7, so the verdict becomes CAUTION and the report names
`ts.history` as the reason.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. `ts.history` would move to 1.1.0. A series with at least one possible fold is
not affected.

## Evidence (test output, calibration numbers, references)

| Series | Folds possible | `ts.history` now | Verdict now | With the cap |
|---|---|---|---|---|
| 40 days, horizon 14 | 0 | 0.35 (FAIL) | GO, 0.90 | 0.20, CAUTION |
| 3 years of days, horizon 7 | 5 or more | 1.00 | GO | unchanged |

## Alternatives considered

- Make `ts.history` blocking when no fold is possible, for NO-GO. Too hard: a short series can
  still be forecast with a naive method or pooled with others.
- Take the worst of the three terms instead of a blend. It would also lower series that have
  folds and few seasons, which the blend treats mildly on purpose.
