---
proposal: 0009
title: In large files, the outlier check skips most whole-number columns
affects: [SPEC-01@1.1.0, R-01.7]
status: Proposed   # 0013 is accepted and built, so this can be decided now
date: 2026-12-17
---
## Problem

SPEC-01 4.2 calls a whole-number column `numeric_discrete` when it has at most
`max(20, 0.05 × rows)` distinct values. `quality.outliers` looks only at `numeric_continuous`.

With 400 rows the limit is 20 distinct values, which fits star ratings. With 48,842 rows it's 2,442.
Ages, hours, counts and whole-currency amounts all fall under it, so the bigger the file, the fewer
columns are checked. The report doesn't say that they were left out.

In the adult census data, one of six numeric columns is checked.

## Proposed change (exact new text or formula)

4.3, `quality.outliers`: "Applies to `numeric_continuous` columns, and to `numeric_discrete` columns
with more than 20 distinct values." Types stay as they are.

**What Phase 1 does now:** the spec as written.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR: the score changes for the same data. `quality.outliers` goes to 2.0.0.

## Evidence (test output, calibration numbers, references)

Adult (48,842 rows), outlier rate by the check's own rules:

| Column | Type | Distinct | Rate | Checked now |
|---|---|---|---|---|
| fnlwgt | continuous | 28,523 | 0.012 | yes |
| age | discrete | 74 | 0.001 | no |
| hours-per-week | discrete | 96 | 0.185 | no |
| capital-gain | discrete | 123 | 0.000 | no |
| capital-loss | discrete | 99 | 0.000 | no |
| education-num | discrete | 16 | 0.049 | no, and still not after the change |

The mean rate would go from 0.012 to 0.040, and the check's score from 0.97 to 0.67. Most of that
is `hours-per-week`, where many people work exactly 40 hours and anyone outside 25 to 55 is flagged.
That is a fair description of the column and arguably a harsh score.

The change wouldn't catch the best-known oddity in this dataset: 244 people have a capital gain of
exactly 99,999. Over half the values are 0, so the median, MAD and quartiles are all 0, and the
check has no scale to judge by. A later proposal could look for repeated extreme values.
