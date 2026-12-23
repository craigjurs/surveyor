---
proposal: 0022
title: coverage.discrepancy is shown and does not count in the score
affects: [SPEC-03@1.0.0 (now 1.1.0), section 4.4.4, SPEC-02 rubric]
status: Accepted
date: 2026-12-23
---
## Problem

SPEC-03 4.4.4 calls `coverage.discrepancy` "an interpretable summary (low weight)" and gives no
weight. A check without an entry in the rubric has weight 1.0, the same as `coverage.holes`.

Its anchors (ratio 2 scores 1, ratio 50 scores 0) fit points that were designed to be even. Data
that was observed is never that even:

| Data | Ratio to random points | Score |
|---|---|---|
| Uniform random, 3 columns | about 1 | 1.00 |
| Clean Gaussian, 2 to 8 columns | 83 to 158 | 0.00 |
| Clean churn example of the skill evaluation | 110 | 0.00 |
| `breast_cancer` | 61 | 0.00 |
| `california_housing`, `titanic`, `adult` | 789, 1,041 and 1,193 | 0.00 |
| `wine`, `iris`, `diabetes` | 12, 13 and 19 | 0.43, 0.41 and 0.30 |

A scored check below 0.30 holds back a GO (SPEC-02). So this check alone turns clean data into
CAUTION: the clean churn example has an overall score of 0.958 and every other coverage check at
1.00, and its verdict is CAUTION with `held_back_by: ["coverage.discrepancy"]`.

## Proposed change (exact new text or formula)

SPEC-03 4.4.4, replace "(low weight)" with:

> The check has weight 0 in the built-in rubric for every task. It appears in the report with its
> score and evidence, and it doesn't enter the category score or hold back a verdict.

SPEC-02, built-in rubric: add `"coverage.discrepancy" = 0.0` to the check weights of every task
that has a coverage category.

**What the code does now:** weight 0 in the built-in rubric, which is now version 1.1.0. The
numbers above are from weight 1.0, which a rubric file of your own can set again.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-03 (a weight is stated where none was). The rubric version goes from 1.0.0 to
1.1.0.

## Evidence (test output, calibration numbers, references)

The table above. With weight 0 the clean churn example scores 1.000 and GO, and
`breast_cancer` is held back only by `target.leakage`, as before Phase 3.

The other way out is to move the anchors, for example to ratios of 100 and 5,000. I don't
recommend it: the ratio grows with the number of columns and rows, so no pair of anchors fits a
2-column and an 8-column space alike. Fang, Li and Sudjianto (2006) use the statistic to compare
designs of one size, which is how the concept page now explains it.
