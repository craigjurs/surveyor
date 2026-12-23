---
spec_id: SPEC-03
title: Coverage - Sobol probes, discrepancy, holes, density and categorical cells
version: 1.1.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2.2]
last_updated: 2026-12-23
---

# SPEC-03 Coverage

## 1. Purpose

Map how well the data covers its own feature space. Find empty regions (holes) inside the data,
over-crowded regions, rare or missing category combinations, groups whose coverage is worse than
the whole, and (when the user supplies deployment data) regions where the model will be used but
has no training data.

The analogy for the docs: a Sobol sequence is a set of evenly spaced weather stations dropped
over the map. Stations far from any town are gaps. Stations with a crowd of towns around them are
dense spots.

## 2. Scope

**In scope:** the shared coverage space (scaling and dimension reduction), Sobol probes, a support
envelope, six coverage checks, an optional `reference` dataset.

**Out of scope:** coverage of text embeddings (SPEC-06 reuses these tools on embeddings).

## 3. Requirements

- **R-03.1** `surveyor.coverage.space.build_space(ctx)` builds the coverage space once per survey
  and caches it (`cache_keys.COVERAGE_SPACE`), following 4.1.
- **R-03.2** Probes come from `scipy.stats.qmc.Sobol(d, scramble=True, seed=<ctx rng>)` using
  `random_base2(m)`, so probe counts are powers of two.
- **R-03.3** The support envelope follows 4.3 and is deterministic given the seed.
- **R-03.4** The six checks in 4.5 are implemented as specified.
- **R-03.5** Hole regions are reported in **original feature units** (inverse of the scaling and
  of PCA where used), as centre and per-feature ranges.
- **R-03.6** `survey(reference=df)` enables `coverage.reference`; the reference frame is profiled
  with the training schema, and columns missing from it are reported.
- **R-03.7** All coverage checks finish in under 60 s for 200,000 rows × 30 numeric features with
  defaults (`slow` benchmark).
- **R-03.8** Every coverage check states in evidence the dimension used, whether PCA was applied,
  and the explained variance kept.

## 4. Design and algorithms

### 4.1 Coverage space

Input columns: `numeric_continuous` and `numeric_discrete` feature columns (target excluded),
but leave out (proposal 0021):
- a column with at most `coverage.counted_levels` (default 20) distinct values. It is counted
  like a category column by `coverage.categorical` and may be a group column of
  `coverage.stratified`;
- a column with a missing rate above `coverage.max_missing_rate` (default 0.5);
- a column where one value fills more than `coverage.max_mode_share` (default 0.5) of the rows.

Evidence of every check that uses the space lists these columns with the reason, under
`left_out_columns`, and the summary of `coverage.holes` names them. A column that is left out
of the space is still read by every other check.

Requires at least 2 input columns; otherwise numeric coverage checks are SKIPPED.

If `coverage.log_long_tails` is true (default), a column that meets the long-tail rule of
`quality.outliers` (SPEC-01 4.3: no negative value, quartile skewness above 0.2, tails more even
on a log scale) is replaced by its logarithm before the scaling. Values below the column's
smallest positive value count as that value. Regions are converted back, so they are still
reported in original units. Evidence lists the columns under `log_scaled_columns` (proposal
0023).

1. Rows: `ctx.sample(coverage.max_rows=20_000, "coverage")`. Drop rows with any missing value in
   the input columns; record `dropped_missing_rows`. If more than 50% would be dropped, impute
   the median instead and record `imputed=True`.
2. Robust min-max scaling per column: clip to the [0.5%, 99.5%] quantiles, then map to [0, 1].
   Columns whose clipped range is zero are dropped and listed.
3. Dimension: let `d0` be the number of columns. If `d0 <= coverage.max_dims` (default 8), use
   the scaled columns directly. Otherwise run PCA (on the scaled data, centred) and keep the
   smallest `k` components explaining ≥ 90% of variance, capped at `max_dims`; then rescale each
   kept component with the same robust min-max rule. Store the PCA model and scalers for inverse
   transforms.
4. Output `CoverageSpace`: matrix `U` (n × d in [0,1]^d), column names or component names,
   transforms, `pca_used`, `explained_variance`, `d`.

Why `max_dims = 8`: emptiness grows exponentially with dimension, so holes beyond about 8 to 10
dimensions say more about dimension than about the data. Pairwise views (4.5.3) cover the rest.

### 4.2 Reference distances

Fit `sklearn.neighbors.NearestNeighbors` (KD-tree, Euclidean) on `U`.
- `d_nn`: distance from each data point to its nearest other data point (k=2, take the second).
- `tau = coverage.hole_factor (1.5) × quantile(d_nn, 0.95)`.

`tau` is the "how far is too far" ruler, set by the data's own spacing so it adapts to n and d.

If `coverage.grid_floor` is true (default), `tau` is at least the largest, over the dimensions
of the point set, of the median gap between neighbouring distinct values of that dimension. A
column of whole numbers then has no holes between its steps (proposal 0023).

### 4.3 Support envelope

Not every empty part of the cube is a problem: correlated features leave corners empty on
purpose. Holes are only counted **inside the data's support**, approximated by an intersection of
slabs (a polytope approximation of the convex hull):

1. Draw `M = coverage.envelope_directions (256)` random unit vectors in R^d (Gaussian, normalised;
   include the d coordinate axes as the first d directions).
2. For each direction `w`, project the data `U @ w` and store the quantiles at
   `coverage.envelope_quantile` (0.05) and one minus it (proposal 0024; 1.0.0 said 0.01).
3. A point `x` is inside the envelope if, for every direction, `x @ w` lies within its quantile
   interval.

### 4.4 Probes

- Probe count `P = 2^m` with `m = clip(ceil(log2(4 × n)), 10, 15)` (1,024 to 32,768).
- Generate Sobol points in [0,1]^d.
- `inside` = probes inside the envelope. If fewer than 256 probes are inside, double `P` once
  (up to 2^16) and retry; if still fewer, set confidence to 0.5 and continue.

### 4.5 Checks

All checks: category `coverage`, `applies_to = {classification, regression, clustering,
representation, any}` unless stated, not blocking.

#### 4.5.1 coverage.holes (v1.0.0)

1. For each inside probe, distance to the nearest data point. `hole` if distance > `tau`.
2. `hole_fraction` = holes / inside probes.
3. Group hole probes into regions with `DBSCAN(eps=1.5 × tau, min_samples=3)`. Noise probes are
   ignored as regions but count in `hole_fraction`.
4. For each region (largest 10 by probe count): `volume_share` = region probes / inside probes;
   centre (mean of region probes) and per-dimension [min, max] of region probes, both inverse
   transformed to original units (for PCA spaces: report the centre in original units and the
   ranges in component units, plus the top 3 original features loading on each component).

Score: `ramp(hole_fraction, good=0.02, bad=0.25)`.
Confidence: `0.5` if PCA used with explained variance < 0.8; `0.75` if `d >= 7`; else `1.0`;
minimum of applicable values.

Evidence: `hole_fraction, n_inside_probes, tau, regions: [...]`, plus a figure spec: the first two
dimensions divided into a 40 by 40 grid. One series holds the centres of the cells that contain
at least `privacy.min_label_count` rows, and one holds up to 400 hole probes. No row of the data
is in the figure (proposal 0026, R-00.23).

#### 4.5.2 coverage.density (v1.0.0)

Over-dense regions: data piled into a small part of the support.
1. Assign every data point to its nearest inside probe (Voronoi cell of the probe set).
2. Counts per inside probe `c_i`. Expected `λ = n / n_inside`.
3. `top5_share` = share of rows in the 5% of cells with the highest counts.
4. `gini` = Gini coefficient of `c_i` (including zero cells).
5. Dense regions: cells with `c_i > poisson.ppf(0.999, λ)` and `c_i >= 10`; merge adjacent dense
   cells with DBSCAN on probe coordinates (eps = 1.5 × tau); report the largest 10 with row share
   and centre in original units.

Reference for comparison: compute the same `top5_share` for a uniform random sample of n points
from inside the envelope (rejection sampling from the cube, seeded); call it `top5_uniform`.
`excess = top5_share − top5_uniform`.

Score: `ramp(excess, good=0.15, bad=0.60)`. Confidence 0.75 (real data is never uniform; this is
a soft signal).

#### 4.5.3 coverage.pairwise (v1.0.0)

High-dimensional emptiness hides simple 2D gaps. For the top `coverage.max_pairs` (30) feature
pairs (ranked by the larger of the two features' variance after scaling when no target; by mutual
information with the target when a target exists, using `mutual_info_*` on 10,000 rows):
- 2D space from the scaled columns (no PCA), probes `2^10`, envelope with `M = 64`, `tau` from
  the pair's own `d_nn`.
- per-pair `hole_fraction`.

`worst_pairs`: top 5 pairs by hole fraction, each with its largest hole region in original units.
Score: `ramp(quantile(pair_hole_fractions, 0.9), good=0.05, bad=0.35)`.

#### 4.5.4 coverage.discrepancy (v1.0.0)

Global evenness score using the centred L2 discrepancy, as an interpretable summary. The check has
weight 0 in the built-in rubric for every task. It appears in the report with its score and
evidence, and it doesn't enter the category score or hold back a verdict (proposal 0022).
1. `D_data = scipy.stats.qmc.discrepancy(U_s, method="CD")` where `U_s` is a 2,000-row sample of
   `U` (discrepancy is O(n² d)).
2. Reference: `D_unif` = median of the same statistic over 20 uniform random samples of the same
   size drawn from the cube; `D_sobol` = statistic for the first 2,000 points of a scrambled
   Sobol sequence (2,048 points, take 2,000).
3. `ratio = D_data / D_unif`.

Score: `log_ramp(ratio, good=2.0, bad=50.0)`. Confidence 0.5. Severity never FAIL from this
check alone (cap at WARN) because uneven coverage is often legitimate.

Evidence: `D_data, D_unif, D_sobol, ratio`, and a one-line note: "Low discrepancy means even
coverage; real data is rarely even, so read this with coverage.holes."

#### 4.5.5 coverage.categorical (v1.0.0)

Requires `categorical>=1`. Uses categorical and boolean feature columns with ≤ 50 levels (others
listed as excluded). For classification, the target is added as a stratifying column.

1. Single columns: levels with count < `min_cell` (default 30) are rare.
2. Pairs (all pairs of the first 20 columns by fewest levels): contingency tables. For each cell,
   expected count under independence `E = n × p_a × p_b`. A cell is an **unexpected gap** if
   observed < `min_cell` while `E ≥ 2 × min_cell`. A cell is **thin** if `E < min_cell`
   (too little data to judge; counted, not scored).
3. Full combination: if the product of levels across all included columns ≤ 10,000, count every
   combination; report `n_empty_combinations`, `n_thin_combinations`, and the 20 most common
   empty combinations ranked by expected count.

`gap_rate` = unexpected gap cells / cells with `E ≥ 2 × min_cell`.
Score: `blend([(ramp(gap_rate, 0.02, 0.30), 0.7), (ramp(rare_level_share, 0.02, 0.20), 0.3)])`
where `rare_level_share` = rows in rare levels / (rows × columns).

#### 4.5.6 coverage.stratified (v1.0.0)

Per-group numeric coverage, as discussed with the owner: run the hole analysis inside each
category group, using the **same** coverage space (scaling and PCA fitted on all data).

Groups: combinations of up to 2 categorical columns (the 2 with the highest mutual information
with the target if a target exists; else the 2 with fewest levels ≥ 2), plus the target classes
for classification. Groups with ≥ `min_group_rows` (200) rows are analysed, largest first, up
to `max_groups` (50). Smaller groups are listed as "too small to map".

For each group: the envelope and `tau` are computed from the group's own points (so a group is
judged against its own support), probes as 4.4 with `m` from the group size. Record
`hole_fraction_g`.

`excess_g = hole_fraction_g − hole_fraction_all`. Worst group excess and share of groups with
`excess_g > 0.10`.

Score: `blend([(ramp(max_excess, 0.05, 0.40), 0.5), (ramp(share_bad_groups, 0.0, 0.5), 0.5)])`.
Evidence: per-group table (group labels, rows, hole fraction, excess), list of too-small groups
with counts. Note in explanation: small groups look patchier because of fewer points; groups
under `min_group_rows` are not judged.

#### 4.5.7 coverage.reference (v1.0.0)

Only when `reference` is given. Two parts:

1. **Out-of-coverage share.** Build `U_ref` by applying the training coverage transforms to the
   reference rows (sample up to 20,000). For each reference point, nearest-training distance;
   `ooc_share` = share with distance > `tau`. Report the largest out-of-coverage regions
   (DBSCAN as in holes) in original units.

   If `coverage.count_unseen_levels` is true (default), a reference row is also not covered
   when its value in a counted column (a category column with at most 50 levels, or a numeric
   column left out of the space for its few values) occurs in no training row.
   `unseen_level_share` is the share of such rows, `unseen_levels` lists the values with their
   row counts (a value with fewer than `privacy.min_label_count` rows is shown as `<rare>`),
   and `not_covered_share` is the share of rows that are far or have such a value (proposal
   0021).
2. **Adversarial validation.** Label training rows 0 and reference rows 1 (balanced sample, up to
   20,000 each), fit `HistGradientBoostingClassifier(max_iter=100)` with 5-fold stratified CV on
   all shared feature columns (prep as SPEC-02), out-of-fold AUC `adv_auc`. AUC near 0.5 means
   the two sets look alike. Report the top 10 features by permutation importance on one fold.

Score: `blend([(ramp(not_covered_share, 0.02, 0.20), 0.6), (ramp(adv_auc, 0.60, 0.90), 0.4)])`.
Without `count_unseen_levels`, `not_covered_share` equals `ooc_share`.
Applies to any, classification, regression, clustering and representation. Not blocking.

## 5. Configuration

```toml
[coverage]
max_rows = 20_000
max_dims = 8
hole_factor = 1.5
envelope_directions = 256
envelope_quantile = 0.05
max_pairs = 30
min_cell = 30
min_group_rows = 200
max_groups = 50
counted_levels = 20
max_missing_rate = 0.5
max_mode_share = 0.5
log_long_tails = true
grid_floor = true
count_unseen_levels = true
```

`envelope_quantile = 0.01`, `counted_levels = 0`, `max_missing_rate = 1.0`,
`max_mode_share = 1.0` and `false` for the last three give the method of version 1.0.0.

Per-check score anchors are configurable under `[checks."coverage.*"]` with the names used
above (for example `good_hole_fraction = 0.02`).

## 6. Evidence and output schema

As listed per check. Region objects share one shape:
`{volume_share | row_share, n_probes | n_rows, center: {feature: value}, ranges: {feature: [lo,
hi]}, space: "original" | "pca", top_loadings: {component: [[feature, loading], ...]}}`.

## 7. Tests

- Unit: robust scaling round-trip; PCA inverse; envelope contains the data's 1–99% core and
  excludes a far point; Sobol probe count rules; `tau` grows when data is thinned.
- `coverage.holes`: `with_hole(cols=[x0,x1], center=(0,0), radius=1.0)` on 2D Gaussian data →
  hole fraction rises by ≥ 0.05 over clean and a reported region centre lies within 0.5
  (original units) of the planted centre. The same hole in two of five columns:
  `coverage.pairwise` lists that pair first, with a hole fraction above 0.10 (in 5D the hole is
  a tube through the other dimensions, which `coverage.holes` can't see; proposal 0025). Clean
  Gaussian → score ≥ 0.8. Correlated 2D data (ρ = 0.95) → no false hole (empty corners are
  outside the envelope).
- `coverage.density`: `with_cluster(share=0.4)` → score ≤ 0.5 and a dense region near the
  planted centre.
- `coverage.pairwise`: a hole visible only in the (x2, x3) projection of 10D data → that pair in
  `worst_pairs`.
- `coverage.discrepancy`: Sobol points as data → ratio < 1; uniform → ratio ≈ 1; one tight blob →
  high ratio.
- `coverage.categorical`: two independent 4-level columns, then delete one combination that
  should hold ~300 rows → reported as an unexpected gap.
- `coverage.stratified`: the yes/no example — remove a region only from the "no" group →
  that group's excess > 0.10, "yes" group fine.
- `coverage.reference`: reference shifted by 2σ in x0 → `ooc_share` high and `adv_auc` > 0.9;
  reference drawn from the same generator → AUC < 0.6.
- Ladders: hole radius 0 → 1.5 (monotone); cluster share 0 → 0.6.
- Determinism: same seed gives identical regions.

## 8. Calibration additions

Add `coverage` expectations to `wine`, `breast_cancer` and `california_housing` (network): no
blocking failures, coverage category reported. Add degraded variants: `wine+hole` removes a
band in the middle of the column with the most variance and scores below `wine` on coverage.
`california+region_drop` removes a box in the middle of the state and scores below
`california_housing` on `coverage.pairwise`, by 0.15 or more (proposal 0025).

## 9. Concept docs to write

`sobol-sequences.md`, `discrepancy.md`, `coverage-holes.md` (probes, tau, envelope),
`curse-of-dimensionality.md`, `adversarial-validation.md`, `category-combinations.md`.

## 10. Acceptance criteria

- [ ] All checks implemented; regions reported in original units.
- [ ] Section 7 tests pass.
- [ ] Review packet shows the holes figure for `wine+hole` and `california+region_drop`.
- [ ] Performance benchmark (R-03.7) passes.

## 11. Open questions

- The `hole_factor` and score anchors are first guesses; calibration (SPEC-CAL) should tune them.
  Any change is a MAJOR spec bump with calibration evidence attached.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-23): proposals 0021 to 0026: which columns form the coverage space, long tails
  and whole numbers, the outline at 5%, unseen categories in `coverage.reference`, the holes
  figure, and the hole tests.
