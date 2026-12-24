---
proposal: 0042
title: quality.duplicates and quality.size for a forecasting task
affects: [SPEC-01, quality.duplicates and quality.size; SPEC-05@1.1.0, section 4.3]
status: Proposed
date: 2026-12-24
---
## Problem

Two quality checks were written for tables of independent rows and misread a series.

1. `quality.duplicates` also counts "hidden" duplicates: rows that are equal once identifiers
   and time are ignored. In a series with one value column, that is every repeated value. The
   weekly CO2 series gets 74.5% hidden duplicates, a failed check, and a verdict held at
   CAUTION, for values such as 316.1 appearing in more than one week.
2. `quality.size` judges rows for each feature. A series has no features in that sense. 309
   yearly observations of sunspots get a warning for being few rows. Whether a history is long
   enough depends on the season and the horizon, and `ts.history` measures that.

## Proposed change (exact new text or formula)

> `quality.duplicates`, task `forecasting`: the time column and the group columns stay in the
> comparison for hidden duplicates. Two rows are duplicates only if they are the same series at
> the same time with the same values. (Rows that share a time and differ are counted by
> `ts.index_integrity`.)
>
> `quality.size`, task `forecasting`: the hard limit on rows stays. Above it the check returns
> INFO with the row count and points to `ts.history`.

`quality.duplicates` moves to 1.1.0 and `quality.size` to 1.2.0. Other tasks are unchanged.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-01 MINOR, SPEC-05 MINOR. Only the new task is affected.

## Evidence (test output, calibration numbers, references)

- co2 before: `quality.duplicates` FAIL, 74.5% hidden duplicates, verdict CAUTION. After: PASS
  1.0, verdict GO.
- A daily series rounded to tens (400 rows): 0 hidden duplicates for the forecasting task.
- `tests/unit/test_quality.py` passes unchanged for the other tasks.

## Alternatives considered

Give both checks weight 0 for forecasting. True copies of a row would then go unseen.
