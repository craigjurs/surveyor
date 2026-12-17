# ADR-0017: Folds and threads for the quick models

**Status:** Accepted
**Date:** 2026-12-17

## Context

R-02.6 asks for folds that respect the task, and R-02.7 sets a time limit.

## Decision

- Classification with groups uses `StratifiedGroupKFold`. Rows of one group stay together, as in group
  K-fold, and class shares stay close to equal as well.
- A class that is missing from a training fold gets probability 0. Metrics are computed here, because
  scikit-learn's scorers reject such folds. Tests compare them with scikit-learn.
- `target.learning_curve` reuses the folds and the full-size scores of `target.signal`. The result is
  the same when only one of the two runs.
- Models use half of the processors. On an Apple M1, where half of the cores are slow, this made one
  fit on 40,000 rows about twice as fast as using all. Predictions were identical with 1, 2, 4 and 8
  threads.
- The thread limit comes from `threadpoolctl`. scikit-learn always installs it, so it isn't listed as a
  dependency of its own.

## Consequences

On a server with many equal cores, half of them sit idle during these checks.
