---
proposal: 0013
title: Look for outliers on a log scale when a column has a long tail
affects: [SPEC-01@2.0.0, R-01.7]
status: Proposed
date: 2026-12-17
---
## Problem

`quality.outliers` assumes that values spread evenly around the median. Prices, counts and incomes
don't: most values are small and a few are very large. The check calls that long tail outliers. In the
clean `movies` file, 24% of the vote counts are "outliers", so cleaning the file lowers its score.

The owner asked to fix this before whole-number columns are added to the check (proposal 0009).

## Proposed change (exact new text or formula)

SPEC-01 4.3, `quality.outliers`, version 2.0.0, before the modified z-score:

"Quartile skewness is `(Q1 + Q3 - 2 * median) / (Q3 - Q1)`. If a column has no negative value, its
quartile skewness is above 0.2, and the logarithms of its positive values have a smaller absolute
quartile skewness, the rules below run on those logarithms. Zeros then count as normal values. The
method name gets the suffix `_log`, and the fences are converted back."

Quartiles are used because a few real or planted outliers hardly move them.

**What the code does now:** the rule without this change.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR for SPEC-01 and for the check: scores change.

## Evidence (test output, calibration numbers, references)

A prototype, without the "smaller skewness" condition:

| Data | Outliers in the column | Check score |
|---|---|---|
| `movies`, clean, vote counts | 24.0% to 0.0% | 0.00 to 1.00 |
| `titanic`, fare | 18.3% to 0.3% | 0.40 to 0.90 |
| `breast_cancer` | 12 of 30 columns go down | 0.78 to 0.99 |
| log-normal data with no outliers | 8.3% to 0.0% | |
| `wine` with 3% planted outliers | one of 13 columns misses them | 0.75 to 0.77 |
| `wine` with 6%, 12% and 15% planted | no change | 0.39, 0.00, 0.00 |

On `titanic`, age got worse, from 0.8% to 5.4%, because its logarithms are less even than the ages.
The condition on the logarithms is there to prevent that.
