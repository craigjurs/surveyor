---
proposal: 0023
title: Long-tailed columns on a log scale, and a ruler no shorter than a whole-number step
affects: [SPEC-03@1.0.0 (now 1.1.0), sections 4.1, 4.2 and 5]
status: Accepted
date: 2026-12-23
---
## Problem

Two more shapes of ordinary columns produce empty regions that are not real.

1. **Long tails.** Prices, counts and incomes have many small values and a few large ones. On the
   linear scale of 4.1 the rows sit in one corner and the rest of the range looks empty. With
   proposal 0021 applied, `titanic` has two columns left, `age` and `fare`, and `coverage.holes`
   still reports 16% of the area as empty, around a fare of 184.
2. **Whole-number steps.** A column such as house age in years (52 values) or hours per week lies
   on lines. Next to a measured column, rows are dense along each line, so the ruler `tau` of 4.2
   becomes shorter than the distance between two lines, and every strip between lines is a hole.
   In `adult`, `fnlwgt` with `hours-per-week` shows 42% of the area as empty.

## Proposed change (exact new text or formula)

SPEC-03 4.1, before the scaling:

> If `coverage.log_long_tails` is true (default), a column that meets the long-tail rule of
> `quality.outliers` (SPEC-01 4.3: no negative value, quartile skewness above 0.2, tails more even
> on a log scale) is replaced by its logarithm. Values below the column's smallest positive value
> count as that value. Regions are converted back, so they are still reported in original units.
> Evidence lists the columns under `log_scaled_columns`.

SPEC-03 4.2, after the definition of `tau`:

> If `coverage.grid_floor` is true (default), `tau` is at least the largest, over the dimensions
> of the point set, of the median gap between neighbouring distinct values of that dimension.

SPEC-03 5, add both settings.

**What the code does now:** both settings exist and are true. Setting them to false gives SPEC-03
1.0.0 as written.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR, with proposal 0021 (SPEC-03 1.1.0): no coverage score has been published.

## Evidence (test output, calibration numbers, references)

Coverage category score with proposals 0021 and 0022 applied, without and with these two.

| Dataset | Without | With | What changed |
|---|---|---|---|
| `titanic` | 0.69 | 0.94 | `fare` on a log scale: holes 0.38 to 0.94 |
| `adult` | 0.66 | 0.79 | pairwise 0.00 to 0.65 (`fnlwgt` with `hours-per-week`: 42% to 19%) |
| `breast_cancer` | 0.94 | 0.97 | 13 columns on a log scale |
| `wine` | 0.99 | 1.00 | 2 columns on a log scale |
| `iris`, `diabetes` | 0.55, 1.00 | the same | |

Planted holes are still found: the tests of SPEC-03 section 7 pass with both settings on.
The long-tail rule is the one accepted in proposal 0013, so one column is read the same way by
both checks.
