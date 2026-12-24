---
proposal: 0039
title: ts.structural_breaks: noise measured one season apart, and a steady trend removed first
affects: [SPEC-05@1.1.0, section 4.3 ts.structural_breaks]
status: Proposed
date: 2026-12-24
---
## Problem

The text estimates the noise from first differences of the deseasonalised series and accepts a
split when it lowers the cost by more than `2 σ̂² log(n)`. Two kinds of series break this.

1. **A season.** After STL the remainder is smoother than the original noise, so first
   differences under-estimate `σ̂`, and small wiggles that STL left behind pass as breaks.
2. **A steady trend.** A straight rise is best approximated by steps. Binary segmentation cuts
   it into up to 5 "regimes", the last of which is short, and the score falls. A trend is not a
   break.

## Proposed change (exact new text or formula)

> Binary segmentation for changes in mean on the level of the series: the series without its
> seasonal component (STL if statsmodels is available, else proposal 0040), and without its
> steady slope.
> - Noise: `σ̂ = 1.4826 × MAD(y_t − y_{t−m}) / sqrt(2)` on the **original** series, with
>   differences one season apart (first differences if `m = 1`). A seasonal pattern drops out
>   of these differences, and a few jumps hardly move a median.
> - Steady slope: the median of `(y_t − y_{t−L}) / L` with `L = n // 2`, taken out as a
>   straight line before the search. A jump moves few of these differences. A trend moves all.
> - Cost, penalty `2 σ̂² log(n)`, minimum segment length `max(m, 10)` and the limit of 5 breaks
>   as before.

Evidence adds `trend_removed_per_period`, `noise_from` and `season_removed_by`.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. The check is new, so no released score changes.

## Evidence (test output, calibration numbers, references)

100 series for each row, monthly, 200 observations:

| Series | Text as written | This proposal |
|---|---|---|
| season and noise, no break | a break in 23 to 32 of 100 | a break in 1 to 3 of 100 |
| straight trend and noise, no break | up to 5 breaks, last regime "recent" | no break in 93 to 99 of 100 |
| jump of 3 to 4 times the noise at 90% | | found in 100 of 100 |

A slope from differences a few steps apart was tried first. It is too noisy and made the trend
case worse. Differences half the series apart give a steady slope.

Still read as breaks, and said so on the concept page: a curved trend, and a random walk.

## Alternatives considered

- A piecewise-linear model (breaks in slope and level). The right tool for curved trends, and a
  larger change than this phase should make.
- A higher penalty. It hides small real breaks and the false ones from a trend alike.
