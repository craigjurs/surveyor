---
proposal: 0041
title: Season length for frequencies such as 15 minutes, and a stricter test for a season read from the series
affects: [SPEC-05@1.1.0, section 4.2]
status: Proposed
date: 2026-12-24
---
## Problem

1. **Multiples.** The table gives a season for `min`, `h`, `D` and so on. Data every 15 minutes
   or every 2 hours is common and is not in the table. Read as `min`, a 15-minute series would
   get a season of 60 steps, which is 15 hours and means nothing.
2. **A season read from the series.** For a step index the text takes "the lag in 2..n/3 with
   the highest ACF peak above the 95% white-noise band". That band, `1.96 / sqrt(n)`, is for one
   lag. With a hundred lags tried, most series of pure noise pass it somewhere.
3. **Names of sub-second steps.** pandas calls milliseconds `ms`. Read without care, that is
   `MS`, month start.

## Proposed change (exact new text or formula)

> For a frequency of `c` units, the table is scaled: of the seasons `{s: 3600 and 86400, min:
> 1440 and 10080, h: 24 and 168}` those that `c` divides are kept and divided by `c`. Every 15
> minutes: 96 (a day) and 672 (a week). If none is left, `m = 1`. Other units keep their table
> entry.
>
> "Detected" means the lag in 2..n/3 with the highest ACF peak above the band
> `z / sqrt(n)`, where `z` is the normal quantile at `1 − 0.05 / (number of lags tried)`, so
> that the chance of any lag passing in white noise is at most 5%; else 1.
>
> A step below one second, or one that fits no calendar unit, is recorded as a `Timedelta` with
> `irregular_frequency = True`.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. New in this version, so no released result changes.

## Evidence (test output, calibration numbers, references)

White noise, 300 series for each length, share that gets a season:

| Observations | Band for one lag | Band for all lags |
|---|---|---|
| 200 | 169 of 300 | 6 of 300 |
| 400 | 256 of 300 | 1 of 300 |
| 1,000 | 300 of 300 | 4 of 300 |

Sunspots (309 years): a season of 10 is found with either band. The known cycle is about 11.

The cost: a weak season in a short series is missed. A wave with the same size as the noise in
60 observations is found in 12 of 100 series. The user can set `season_length`.

A false season is the worse error. It adds a seasonal naive forecast, a season term in
`ts.history` and a seasonal adjustment that all rest on nothing.

## Alternatives considered

Keep the band and require the peak to repeat at twice the lag. It works for clean waves and
fails for cycles of uneven length such as sunspots.
