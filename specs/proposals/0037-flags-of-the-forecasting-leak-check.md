---
proposal: 0037
title: ts.exogenous_leakage: which direction is flagged, and when a strong column blocks
affects: [SPEC-05@1.1.0, section 4.3 ts.exogenous_leakage, and section 7]
status: Proposed
date: 2026-12-24
---
## Problem

Three points in the text of `ts.exogenous_leakage` don't hold together.

1. **Direction.** The text flags a peak at a negative lag, "x moves after y", as
   `responds_to_target`. Section 7 asks for the opposite: a lagged copy `x_t = y_{t−1}`, which
   moves after `y`, "is allowed (a legitimate lag feature)", and `x_t = y_{t+1}` "is flagged".
   Section 7 is right. Yesterday's sales are known today. A column that shows tomorrow's target
   is the one that can't exist at forecast time.
2. **A trend makes everything a leak.** The text calls a column a `leak` when it alone reaches
   an out-of-fold R² of 0.98 for the target of the same row. On a series with a trend, the year
   does that. So does any other column that rises steadily. A blocking failure for a calendar
   column is wrong.
3. **The score counts `n_responds`,** which after point 1 no longer exists.

## Proposed change (exact new text or formula)

> For each numeric exogenous column `x` (cap 100):
> - same-time strength: the larger of the out-of-fold R² of the single-feature model of
>   `target.leakage` (folds in time order, R-05.20) and the squared rank correlation.
> - lead and lag: the correlation of the first differences of `x` at time `t` and of `y` at
>   time `t + k`, for `k` from `−m` to `m`. The peak is the `k` with the largest absolute
>   correlation. Of equal peaks the one nearest 0 wins.
>
> Flags, in this order:
> - `known_future`: the user named the column in `[timeseries] known_future`. Exempt.
> - `leak`: same-time strength ≥ 0.98, and the peak is at `k = 0` and above 0.5. The column
>   holds the target of the same moment: its level and its changes.
> - `ahead_of_target`: the peak is at `k > 0` and above 0.5. The column's changes show what
>   the target does later.
> - `lag_of_target`: the peak is at `k < 0` and above 0.5. Allowed, and listed.
> - `tracks_level`: same-time strength ≥ 0.98 and none of the above. The column follows the
>   level of the target and not its changes, as a calendar column does on a trend.
>
> Score: 0.0 and blocking FAIL if any `leak`; else `ramp(n_flagged, good=0, bad=3)`, where
> `n_flagged` counts `ahead_of_target` and `tracks_level`.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. The check is new in this version of the package, so no released score changes.

## Evidence (test output, calibration numbers, references)

Three years of daily data with a week and a year in it, and four added columns
(`tests/unit/test_timeseries.py`):

| Column | Flag | Result |
|---|---|---|
| a copy of `y` | `leak` | blocking FAIL, verdict NO-GO |
| `y` one day later | `ahead_of_target`, peak lag 1 | score 2/3, not blocking |
| `y` one day earlier | `lag_of_target` | PASS, score 1.0 |
| noise | none | |

A day counter on a series with a trend of 0.5 per day: `tracks_level`, not blocking, and
`known_future` after it is named.

## Alternatives considered

- Keep the text and change section 7. Then every lag feature a forecaster builds would count
  against the data.
- Block on same-time R² alone. Then most series with a trend and a date-like column get NO-GO.
