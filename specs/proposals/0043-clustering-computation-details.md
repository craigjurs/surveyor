---
proposal: 0043
title: Clustering: where points are drawn, how many rows each method takes, and a cap on stability
affects: [SPEC-05@1.1.0, section 4.1]
status: Proposed
date: 2026-12-24
---
## Problem

Five details of section 4.1 are open or give wrong answers as written.

1. **Stability without groups.** When the gap statistic finds one group, `cluster.stability`
   runs at `k_silhouette`. Evenly spread points in a box are cut the same way every time, so the
   check can score 1.0 for data that has no groups.
2. **Rows for the gap statistic.** Reference points are drawn inside the support envelope. If
   the data rows are also restricted to the envelope, the far ends of every group are cut off,
   the groups look tighter than they are, and the gap statistic over-counts.
3. **Rows for Hopkins.** The opposite holds: probes lie inside the envelope, so the data rows
   they are compared with must come from there too. Otherwise rows outside it, which have far
   neighbours, lower `H`.
4. **Cost.** K-means with 10 starts for 10 values of `k` on 20,000 rows, then again on 10
   reference sets, then 20 more runs for stability, takes minutes. The text sets no limits
   besides the silhouette subsample.
5. **Mixed tables.** With categories the matrix is the FAMD matrix (SPEC-04), which can have
   hundreds of columns. Distances in that many dimensions say little.

## Proposed change (exact new text or formula)

> **Matrix.** Without categorical features: the coverage space of SPEC-03. With them: the rows
> on the first `min(k90, coverage.max_dims)` directions of the FAMD matrix, where `k90` is the
> number of directions that hold 90% of the variance.
>
> **cluster.tendency:** the `m` data rows are drawn from the rows inside the envelope.
>
> **cluster.structure:** k-means on all rows of the matrix (up to 20,000). Gap statistic on
> 2,000 rows drawn from **all** rows, with reference sets of the same size and `n_init = 3` for
> the references. Mixture BIC on 5,000 rows.
>
> **cluster.stability:** subsamples are drawn from 10,000 rows. If `k_gap == 1`, the score is
> `min(0.4, ramp(mean_ari, good=0.80, bad=0.40))`, as for `cluster.structure`, and the summary
> says so.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR. New in this version.

## Evidence (test output, calibration numbers, references)

- Gap statistic, four groups, five seeds: rows inside the envelope give 5 or 6 groups. All rows
  give 4 in 5 of 5. Iris: 3. Evenly spread points: 1.
- Evenly spread points, 1,000 rows in five columns, three seeds: `k_gap` 1, Hopkins 0.48 to
  0.51, structure 0.07 to 0.10, stability 0.0 to 0.4.
- 200,000 rows in 8 columns: the three checks finish in under two minutes on a laptop and find
  4 groups (`test_a_large_table_is_clustered_on_a_sample_in_reasonable_time`).

## Alternatives considered

Skip `cluster.stability` when `k_gap == 1`. Then the report says nothing where a capped score
says "steady, and still not a finding".
