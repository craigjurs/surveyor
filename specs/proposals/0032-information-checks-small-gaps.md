---
proposal: 0032
title: Small gaps in SPEC-04 - rubric version, weights, features, tasks that come in Phase 5
affects: [SPEC-04@1.0.0 (now 1.1.0), sections 4.3, 5 and 8; SPEC-02 rubric]
status: Accepted
date: 2026-12-23
---
## Problem

Seven places where SPEC-04 does not say enough, or says something that no longer fits.

1. **Rubric version.** The spec says the rubric goes to 1.1.0. It is at 1.2.0 since
   `quality.balance`.
2. **"Low weight".** `info.spectrum` and `info.redundancy` are to have a low weight in the
   supervised rubrics. No number is given.
3. **Severity of `info.spectrum`.** "FAIL allowed for `representation`" says nothing of `any`
   and `clustering`.
4. **Which features get a mutual information.** The spec names "each feature". A category column
   with thousands of levels gives an estimate that means nothing.
5. **Ranking without a target.** `info.redundancy` keeps the top 50 features by relevance. For
   clustering and representation there is no target.
6. **`digits` as `representation`.** The calibration asks for `k_signal >= 10` on digits as a
   representation task. `surveyor.survey` takes that task from Phase 5 on.
7. **Which 95th percentile.** `info.relevance` and `info.noise_floor` compare a value with "the
   95th percentile" of 20 shuffles. The spec doesn't say how to take a percentile of 20 values.
   The usual interpolating one lies just above the second largest of the 20. A value without
   any relation then passes in about 2 cases of 21, not 1 of 20.

## Proposed change (exact new text or formula)

1. `rubric_version` goes to 1.3.0.
2. Weights: `info.spectrum` 0.5 and `info.redundancy` 0.5 in every rubric that has them.
   `info.conditioning` 1.0 for regression and 0.5 for classification, as the spec says.
   `info.relevance` and `info.target_information` 1.0.
3. `info.spectrum` stops at WARN for every task but `representation`.
4. Mutual information is estimated for the features of the FAMD matrix: numeric, yes/no, and
   category columns with at most 50 levels. The others are listed in `excluded_columns`.
5. Without a target, the top 50 are the features with the largest spread: for a numeric column
   the share of rows that differ from the most frequent value, for a category column its entropy
   over the largest possible entropy. The evidence says `selected_by: "spread"`.
6. The digits expectation moves to the calibration of Phase 5. Until then a unit test runs
   `info.noise_floor` as `clustering` and `representation` on a hand-built context.
7. The 95th percentile of B shuffles is the smallest of their values with at least 95% of them
   at or below it (`numpy.percentile(..., method="higher")`). For B = 20 that is the largest
   value, and the test has a level of 1 in 21.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR. Rubric MINOR (1.3.0): new checks with weights, no change to existing weights.

## Evidence (test output, calibration numbers, references)

- Pure noise columns called relevant, 720 columns in 36 datasets of 1,309 rows: 59 (8.2%) with
  the interpolating percentile, 31 (4.3%) with the one proposed. Section 7 asks for at most 10%
  on a single dataset of 20 noise columns, which the first misses about every third time.
- Noise, 10 columns, 2,000 rows, 40 seeds: `k_signal` is above 0 in 4 seeds with the
  interpolating percentile and in 2 with the one proposed.
- Three factors in 12 columns: `k_signal` 3 in at least 4 of 5 seeds, Marchenko-Pastur 3 in all.
- Weights: breast cancer scores 0.869 overall with these weights. `info.spectrum` at weight 1.0
  would pull every dataset with correlated measurements down for a property that tree models
  don't mind.
