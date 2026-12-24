# ADR-0022: Mutual information with sorted arrays in place of scikit-learn's functions

Date: 2026-12-23. Status: accepted.

## Context

SPEC-04 names `sklearn.feature_selection.mutual_info_classif` and `mutual_info_regression` for
`info.relevance` and `info.redundancy`, and R-04.5 asks that all information checks together
take under 60 seconds on 50,000 rows by 100 mixed features.

With scikit-learn's functions, measured on an 8-core laptop on 50,000 by 100 (80 numeric, 20
category columns): `info.relevance` 23.8 s for regression and 12.6 s for classification,
`info.redundancy` about 9 s, `info.noise_floor` 2.5 s. GitHub's machines have 2 to 4 slower
cores, so the limit would not hold there. One feature on 10,000 rows costs scikit-learn 44 ms
against a number target and 24 ms against a class target, and `info.relevance` needs that 21
times per feature (once, and 20 shuffles of the target).

Two more things stood in the way. scikit-learn draws the noise that breaks ties for all columns
of a call from one stream, so the result of a column depends on which other columns are in the
call. And its functions run on one thread.

## Decision

`surveyor.information.knn_mi` holds the same estimators (Kraskov, Stögbauer and Grassberger
2004, estimator 1; Ross 2014), written for one column at a time:

- Distances in one dimension come from sorted arrays: the distance to the k-th nearest value is
  the smallest reach over the k + 1 windows of the sorted array that hold the value, and the
  count within a radius is two binary searches. The ends of the range are then corrected with
  the difference `|a - b| <= r` itself, because `a - r` and `a + r` round.
- Only the joint radius of two continuous columns uses a tree (`scipy.spatial.cKDTree`,
  Chebyshev distance).
- The noise of a column comes from `default_rng([seed, place of the column])`, so a column gives
  the same number alone, in a batch, or on another thread.
- `surveyor.information.mi` shares the columns out over the processors with `run_together`.

Scaling, the size of the noise (1e-10), `nextafter` on the radius, the number of neighbours (3)
and the clip at 0 are those of scikit-learn.

## Evidence

- Against `sklearn.feature_selection._mutual_info._compute_mi_cc` on 60 cases (60 to 5,000
  rows, with ties, rounded values, 70% zeros, values near 1e9): largest difference 0.
- Against `_compute_mi_cd`: largest difference 0 on every case where each class has 8 rows or
  more, and 0 on all 200 cases against scikit-learn's formula with its tree forced. For a class
  of fewer than 8 rows scikit-learn switches to brute-force distances, computed as
  `sqrt(a² - 2ab + b²)`, which rounds. The k-th neighbour then falls inside the radius it
  defines, and the estimate moves by up to 0.012 nats on 60 rows. The sorted arrays are exact
  there.
- A column of whole numbers against three classes, 3,000 rows, 30 seeds of the tie noise:
  scikit-learn 0.2240 with a standard deviation of 0.0099, this module 0.2268 with 0.0101. The
  two agree as well as two seeds of either.
- Speed on 10,000 rows: 23.6 ms against 44.0 ms for two continuous columns, 7.3 ms against
  23.9 ms for a continuous with a discrete column.
- The six information checks on 50,000 by 100 on the same laptop: 12.5 s for regression, 9.5 s
  for classification.

Tests: `test_the_estimators_give_what_scikit_learn_gives`,
`test_counts_within_a_distance_are_exact`, `test_a_column_does_not_depend_on_its_company`,
`test_mutual_information_of_normal_columns_matches_the_formula` in
`tests/unit/test_information.py`.

## Consequences

- No new dependency: SciPy is already required.
- Numbers of columns with many equal values differ from a direct call of scikit-learn in the
  second or third decimal, as two seeds of scikit-learn differ from each other.
- If scikit-learn changes its estimator, this module does not follow by itself. The test against
  scikit-learn's public functions would show it.
