---
proposal: 0014
title: Also compare ranks when looking for a copy of a numeric target
affects: [SPEC-02@1.1.0, R-02.5]
status: Proposed
date: 2026-12-17
---
## Problem

`target.leakage` is the check that should stop a project when a feature is a copy of the target. For
regression it fits a small model and looks for R² of 0.98 or more. Small trees can't reproduce extreme
values, and they need rows. So an exact copy is missed when the target has a long tail, such as a
price, or when there are fewer than about 600 rows.

## Proposed change (exact new text or formula)

SPEC-02 4.4, `target.leakage`, after the regression metric:

"For a numeric feature in a regression task, the metric is the larger of the out-of-fold R² and the
squared Spearman rank correlation with the target, computed on the rows where both are present (at
least 30)."

Thresholds stay. `leak_r2 = 0.98` then also means a rank correlation of 0.99 or more.

**What the code does now:** the rule without this change.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR for SPEC-02 and for the check: some datasets go from a pass to a blocking failure.

## Evidence (test output, calibration numbers, references)

`make_tabular(task="regression")`, seed 0, with an exact copy of the target added. "Long tail" is the
exponential of 1.5 times the same target.

| Rows | Target | R² of the copy (now) | Found now? | Squared rank correlation |
|---|---|---|---|---|
| 100 | even | 0.82 | no | 1.00 |
| 300 | even | 0.97 | no | 1.00 |
| 1,000 | even | 0.99 | yes | 1.00 |
| 5,000 | even | 1.00 | yes | 1.00 |
| 100 | long tail | -0.03 | no | 1.00 |
| 300 | long tail | 0.03 | no | 1.00 |
| 1,000 | long tail | 0.05 | no | 1.00 |
| 5,000 | long tail | 0.04 | no | 1.00 |

Honest features stay far below the limit. The best one has a squared rank correlation of 0.37 in the
synthetic data and 0.35 in `diabetes`.
