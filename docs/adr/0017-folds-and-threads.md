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
- Models are fitted several at a time, each on one thread, with as many at once as there are
  processors. scikit-learn's default is one model on all threads, where the threads wait for each
  other a lot. On an Apple M1, ten fits took 14.6 s the old way with 4 threads and 10.1 s this way.
  The predictions were identical, bit for bit.
- The thread limit comes from `threadpoolctl`. scikit-learn always installs it, so it isn't listed as a
  dependency of its own.

## Consequences

While these checks run, they use every processor. The peak memory is one model for each processor.
