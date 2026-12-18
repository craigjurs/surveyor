---
proposal: 0016
title: Decide on the log scale by the tails, so that ages stay on the plain scale
affects: [SPEC-01@3.0.0, R-01.7]
status: Accepted
date: 2026-12-17
---
## Problem

Proposal 0013 puts a column on a log scale when the logarithms have a smaller quartile skewness.
Quartiles only look at the middle half of the values. For ages in `titanic`, the middle half is more
even on the log scale, but the babies end up far below everyone else. They become outliers: 5.4% of
the ages, where the plain scale has 0.8%.

Proposal 0013 said that its condition prevents this. It doesn't.

## Proposed change (exact new text or formula)

SPEC-01 4.3, `quality.outliers`, replace "the logarithms of its positive values have a smaller
absolute quartile skewness" with:

"the logarithms of its positive values have more even tails. Tail ratio is the larger of `up / down`
and `down / up`, where `up = P95 - median` and `down = median - P5`. The logarithms need a smaller
tail ratio than the values."

**What the code did when this was written:** the rule of proposal 0013, as accepted.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR for SPEC-01 and for the check: scores change for some columns.

## Evidence (test output, calibration numbers, references)

Score of `quality.outliers`, and the columns where the two rules differ:

| Data | Before 0013 | With 0013 | With this change | Columns that differ |
|---|---|---|---|---|
| `titanic` | 0.40 | 0.90 | 1.00 | age: 5.4% outliers to 0.8% |
| `movies`, clean | 0.00 | 1.00 | 1.00 | none |
| `breast_cancer` | 0.78 | 0.99 | 0.99 | none |
| `beers`, clean | 1.00 | 1.00 | 1.00 | none |
| `wine` | 1.00 | 1.00 | 1.00 | none |
| `wine` with 3% planted outliers | 0.75 | 0.77 | 0.77 | ash changes scale, same rate |
| `wine` with 6% and 12% planted | 0.39, 0.00 | 0.39, 0.00 | 0.39, 0.00 | ash at 12%, same rate |
| `diabetes`, `iris` | 1.00 | 1.00 | 1.00 | none |
