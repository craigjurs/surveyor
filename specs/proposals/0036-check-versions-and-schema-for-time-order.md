---
proposal: 0036
title: Version numbers for the checks that learn time order, and the report schema 1.5
affects: [SPEC-05@1.1.0, R-05.20, sections 6 and 10]
status: Proposed
date: 2026-12-24
---
## Problem

R-05.20 says the three model-based checks of SPEC-02 "move to v1.1.0". They are no longer at
1.0.0: `target.signal` was 2.0.0, and `target.leakage` and `target.learning_curve` were 2.1.0.
Section 6 names a schema version that the report has already passed (it is at 1.4).

`info.target_information` (SPEC-04) reads the same out-of-fold predictions as `target.signal`,
so it follows the folds in time order too. R-05.20 doesn't name it.

## Proposed change (exact new text or formula)

R-05.20, last sentence:

> This changes those checks' behaviour, so each gets a MINOR version step from where it stands
> (`target.signal` 2.1.0, `target.leakage` 2.2.0, `target.learning_curve` 2.2.0), and so does
> `info.target_information` (1.1.0), which reads the predictions of `target.signal`. Default
> behaviour without a time column is unchanged.

Section 6:

> Report schema 1.5 adds `task.season_length` and `task.season_length_from` (`task`, `config`,
> `frequency` or `detected`). A report of an older schema loads with both empty.

Section 10: "SPEC-02 checks bumped by a MINOR step with forward-chaining CV when a time column
is set."

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 PATCH: it corrects numbers and names one more check. No behaviour differs from what
R-05.20 already asks.

## Evidence (test output, calibration numbers, references)

- `tests/unit/test_time_folds.py`: 12 tests. Among them, no held-out time is before a training
  time, and the gap equals the horizon.
- Without a time column the scores are identical to version 0.3.1 on two synthetic tables
  (classification and regression, 600 rows): every target check, `info.target_information` and
  the overall score agree to the last digit.

## Alternatives considered

Reset the checks to 1.1.0 as written. Version numbers would then run backwards.
