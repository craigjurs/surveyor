---
proposal: 0040
title: ts.structural_breaks without statsmodels: take out the season, not the level
affects: [SPEC-05@1.1.0, section 4.3 ts.structural_breaks]
status: Proposed
date: 2026-12-24
---
## Problem

Without statsmodels the text uses "the series minus a centred moving average of length m". A
moving average over one season is the level of the series. Subtracting it removes the very
thing the check looks for: after it, a series with a jump of any size is flat again, and no
break can be found.

## Proposed change (exact new text or formula)

> ... else the classical seasonal adjustment: a centred moving average of length `m` gives the
> level; the mean of `series − level` at each place in the season, centred on zero, gives the
> seasonal component; the check runs on `series − seasonal component`.

Evidence `season_removed_by` says `stl`, `classical` or `none` (for `m = 1`).

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 PATCH. It corrects a fallback that can't work as written.

## Evidence (test output, calibration numbers, references)

`test_checks_that_need_statsmodels_say_how_to_install_it`: with statsmodels switched off, a
monthly series with a jump at 90% gives `season_removed_by = "classical"` and at least one
break. With the text as written the same series gives none.

Reference: Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, section 3.4,
"Classical decomposition".

## Alternatives considered

Skip the check without statsmodels. The fallback is 20 lines and needs no dependency.
