---
proposal: 0015
title: Limit the number of trees when there are many classes
affects: [SPEC-02@1.1.0, R-02.5, R-02.7]
status: Accepted
date: 2026-12-17
---
## Problem

The model in `target.signal` and `target.learning_curve` grows 200 trees **for each class**. SPEC-02
allows 1,000 classes, which means 200,000 trees for one fit, and the two checks need 25 fits. R-02.7
sets a limit of 60 seconds but doesn't mention classes.

## Proposed change (exact new text or formula)

SPEC-02 4.4, `target.signal` and `target.learning_curve`:

"With K > 5 classes, `max_iter = max(10, 1000 // K)`, so that a model has about 1,000 trees at most."

R-02.7: add "and up to 10 classes".

**What the code does now:** 200 trees for each class, as specified. It finishes, but slowly.

## Version impact (MAJOR / MINOR / PATCH and why)

MAJOR for SPEC-02: scores change for targets with more than 5 classes.

## Evidence (test output, calibration numbers, references)

3,000 rows and 12 features, on an Apple M1:

| Classes | The two checks together |
|---|---|
| 10 | 73 s |
| 30 | 192 s |
| 100 | 92 s for `target.signal` alone, so about 5 times that for both |

The new rule has not been tried on real data with many classes. If you accept it, I'll compare scores
before and after first.
