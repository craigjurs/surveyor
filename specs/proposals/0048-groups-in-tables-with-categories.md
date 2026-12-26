---
proposal: 0048
title: Counting groups in tables that hold categories
affects: [SPEC-05@1.1.0, section 4.1]
status: Proposed
date: 2026-12-26
---
## Problem

For a table with categories, section 4.1 clusters the FAMD matrix with k-means. The owner asked
on 2026-12-26 whether that is the right technology, since turning categories into numbers can
bring a scaling problem, and asked that k-prototypes and Gower distance with k-medoids be
tried before deciding.

I tried them. Two findings.

**1. FAMD finds the groups better than the other two.** Tables of 600 rows, 4 known groups, 3
number columns and 3 category columns, 5 tables for each situation. The number is the adjusted
Rand index between the true groups and the groups found when the method is told there are 4
(1.00 is the same grouping, 0 is chance).

| Situation | FAMD + k-means | k-prototypes | Gower + k-medoids |
|---|---|---|---|
| Groups show in numbers and categories | 1.00 | 1.00 | 0.95 |
| Groups in numbers only, categories are noise (3, 5 and 20 values) | 0.98 | 0.98 | 0.05 |
| Groups in categories only, numbers are noise | 0.92 | 0.04 | 0.93 |
| Number columns on scales of 1, 1,000 and 0.001 | 1.00 | 1.00 (0.30 without rescaling) | 0.95 |
| Noise categories with a rare value (95% / 5%) | 0.99 | 0.99 | 0.64 |

k-prototypes was run with the default weight of the `kmodes` package for categories, on
standardised numbers. Gower distance used the range of each number column. Time for one table:
0.1 s, 0.3 to 0.9 s and 0.1 s. Gower needs every pair of rows, so 20,000 rows are 400 million
distances.

**2. The count of groups goes wrong in two situations.** Finding the groups and counting them
are separate steps. On the same tables, 3 seeds each, the checks as built report:

| Situation | True | Gap statistic | Silhouette | `cluster.structure` |
|---|---|---|---|---|
| Numbers and categories | 4 | 4, 4, 4 | 4, 4, 4 | 1.00 |
| Numbers only | 4 | 4, 4, 4 | 4, 4, 4 | 0.44 (silhouette 0.30) |
| Unlike scales | 4 | 4, 4, 4 | 4, 4, 4 | 1.00 |
| Categories only | 4 | 1, 2, 1 | 4, 4, 5 | 0.28 to 0.31 |
| Rare value | 4 | **1, 1, 1** | **6, 6, 10** | 0.40, "no groups" |
| No groups | 1 | 1, 1, 1 | 10, 8, 10 | 0.00 |

In the rare-value tables the four groups are as clear as in the first row, and the report says
there are none. FAMD gives a value that 5% of the rows hold a weight of `1/√0.05`, so those rows
sit far out. Silhouette then splits them off as groups of their own, and the gap statistic,
whose reference points are spread over a box that those rows stretch, answers 1.

Also seen: `cluster.tendency` is skipped on most of these tables ("too few test points fit
inside the region"), and gave 1.00 on one table without groups. Rows that share category values
sit on the same spots, which Hopkins reads as bunching. And BIC answers 7 to 10 on every one of
them, because indicator columns are not bell-shaped.

**Not solved.** Three changes were tried and none is right in all six situations:

| Change | Fixes | Breaks |
|---|---|---|
| Every category mismatch costs the same (indicators not weighted by rarity), all columns | none | numbers only: gap says 1 |
| The same, cut to the directions that hold 90% of the variance | rare value: gap 4, silhouette 4 | numbers only: gap says 1; categories only: groups found worse (0.57 to 0.93) |
| Reference tables for the gap statistic drawn column by column (numbers evenly over their range, categories from their own shares) | categories only: 5 or 6 instead of 1 | rare value: 6; numbers and categories: 4 to 6 |

## Proposed change (exact new text or formula)

The owner decided on 2026-12-26: keep FAMD as the default, say in the report when the count is
less certain, and offer the other two distances as a setting "in case they are needed in the
future on different data". All three parts are built.

> **4.1, tables with categories.** `[clustering] mixed_distance` picks how the distance
> between two rows is measured. The three checks run the same way on the points it gives.
>
> - `famd` (default): the rows on the first `min(k90, coverage.max_dims)` directions of the
>   FAMD matrix.
> - `kprototypes`: the standardised number columns next to the indicator columns of every
>   category times `√(gamma / 2)`, so that the squared distance of two rows is the squared
>   difference of their numbers plus `gamma` (default 0.5) for every category column in which
>   they differ (Huang 1998). Then the directions that hold 90% of the variance, at most
>   `coverage.max_dims`.
> - `gower`: Gower's distance (1971) between every two of at most `gower_max_rows` (2,000)
>   rows drawn at random: the mean over the columns of `|a − b| / range` for a number and of
>   0 or 1 for a category. The rows become points by classical scaling of the square root of
>   the distance, which is exact. Then the same cut of directions.
>
> A table without categories ignores the setting. The evidence names the distance under
> `matrix` and `mixed_distance`.
>
> With `famd`, when a category column of the matrix has a value held by fewer than 10% of the
> rows, `cluster.structure` says in its summary that the count is less certain, sets its
> confidence to at most 0.5, lists the columns as `rare_value_columns`, and recommends a second
> run with `kprototypes`.
>
> Calibration holds a table of numbers and categories with four known groups
> (`mixed_groups`) and expects 4 from the gap statistic and from silhouette.

These use the distance of the two methods with k-means, the gap statistic, silhouette and
stability on top. They do not run the k-prototypes or k-medoids algorithms. The reasons: the
three checks need points (the gap statistic compares with evenly spread points), no new package
is needed, and the answers of the three settings can be compared.

The three settings on the 30 tables of the problem section (5 tables each). "Found" is the
adjusted Rand index at 4 groups, "count" what the gap statistic reports.

| Situation | `famd` found / count | `kprototypes` found / count | `gower` found / count |
|---|---|---|---|
| Numbers and categories | 1.00 / 4, 4, 4, 1, 4 | 1.00 / 4, 4, 4, 4, 4 | 0.95 / 4, 4, 4, 4, 4 |
| Numbers only | 0.98 / 4, 4, 4, 4, 4 | 0.98 / 4, 4, 4, 4, 4 | 0.00 / 3, 3, 3, 3, 3 |
| Categories only | 0.92 / 1, 2, 1, 1, 1 | 0.00 / 1, 1, 1, 1, 1 | 0.92 / 4, 7, 5, 10, 5 |
| Unlike scales | 1.00 / 4, 4, 4, 1, 4 | 1.00 / 4, 4, 4, 4, 4 | 0.95 / 4, 4, 4, 4, 4 |
| Rare value | 0.99 / 1, 1, 1, 1, 1 | 0.99 / 4, 4, 4, 4, 1 | 0.64 / 1, 1, 1, 1, 1 |
| No groups (right count: 1) | 1, 1, 1, 1, 1 | 1, 1, 1, 1, 1 | 3, 3, 3, 3, 3 |

Read by column: the count is right in 13 of 30 tables with `famd`, 24 of 30 with
`kprototypes` and 11 of 30 with `gower`. **On these tables `kprototypes` would be the better
default.** It is blind where groups live in categories alone, and `gower` covers that case and
invents groups in noise. This also shows a fourth miss of `famd` that the first run with three
seeds did not: one of five tables with groups in numbers and categories is counted as 1.

The same three settings on the real reference tables, which have no known number of groups
(count by the gap statistic):

| Table | Columns used | `famd` | `kprototypes` | `gower` |
|---|---|---|---|---|
| titanic | 6 numbers, 4 categories | 1 | 1 | 2 |
| hospital | 3 numbers, 10 categories | 2 | 3 | 1 |
| adult | 6 numbers, 9 categories | 1 | 1 | 4 |
| flights | 1 category | 1 | 1 | 1 |
| beers | 5 numbers, no category that can be used | 1 | 1 (setting ignored) | 1 (setting ignored) |

`famd` and `kprototypes` differ on one table of five, `gower` on three. A table whose
categories can't be used (beers) ignores the setting.

On five classic benchmark tables of the UCI archive (downloaded for the test, not in the
repository). Each has a class column, which is hidden and then compared with the groups found
when the method is asked for as many groups as there are classes. 1.00 is a perfect match, 0
is chance. A class is a stand-in for a group, as in the published comparisons.

| Table (rows, classes) | `famd` | `kprototypes` | `gower` |
|---|---|---|---|
| Zoo (101, 7) | 0.74 | 0.64 | 0.68 |
| Credit approval (690, 2) | 0.42 | 0.08 | 0.00 |
| Heart disease, Cleveland (303, 2) | 0.40 | 0.24 | 0.42 |
| Hepatitis (155, 2) | 0.30 | 0.28 | 0.20 |
| German credit (1,000, 2) | 0.06 | 0.07 | 0.00 |
| Mean | 0.38 | 0.26 | 0.26 |

`famd` is best or within 0.02 of the best on all five. Count of groups by the gap statistic
(classes: 7, 2, 2, 2, 2): `famd` 6, 1, 1, 1, 1. `kprototypes` 4, 1, 2, 1, 3. `gower` 6, 4, 6,
2, 1. No method counts the classes well, and two classes need not be two bunches of rows.
Published comparisons (Costa, Papatsouma and Markos 2022; Preud'homme et al. 2021) also rank
FAMD with k-means and k-prototypes above Gower with k-medoids.

Still open, for after Phase 5: which distance should be the default, and whether the report
should run two of them and say where they agree. Thirty made-up tables are not enough to settle
it. It needs real tables with known groups.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-05 MINOR: three new settings (`mixed_distance`, `gamma`, `gower_max_rows`), one new
evidence key, and a lower confidence of `cluster.structure` in the case named.

## Evidence (test output, calibration numbers, references)

The tables above. The generator is `surveyor.testing.synth.make_mixed_frame`. The benchmark
entry `mixed_groups` passes: gap statistic 4, silhouette 4, `cluster.structure` 1.00,
`cluster.stability` 1.00, verdict GO at 0.99. Six slow tests cover three seeds on equal and on
unlike scales.

References: Pagès (2014), *Multiple Factor Analysis by Example Using R*, chapter on FAMD.
Huang (1998), "Extensions to the k-means algorithm for clustering large data sets with
categorical values", *Data Mining and Knowledge Discovery*. Gower (1971), "A general
coefficient of similarity and some of its properties", *Biometrics*.

## Alternatives considered

- **Switch to k-prototypes.** It misses groups that live in the categories (0.04), is 3 to 9
  times slower, and needs the package `kmodes`. Its count of groups would need a gap statistic
  of its own.
- **Switch to Gower with k-medoids.** Noise categories throw it off (0.05), and it does not
  scale past a few thousand rows without sampling.
- **Run all three and report where they agree.** Promising as a later step. It triples the
  cost and needs a rule for disagreement, which is a spec of its own.
- **Leave categories out of clustering.** Simple, and wrong for tables whose groups live in
  the categories.
