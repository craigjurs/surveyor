---
spec_id: SPEC-04
title: Information - spectrum, noise floor, conditioning and mutual information
version: 1.1.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2]
last_updated: 2026-12-24
---

# SPEC-04 Information

## 1. Purpose

Measure how much real information a dataset carries, and how much of it is about the target.
Eigenvalues tell us how many independent ideas the columns hold (the orchestra analogy: 50
instruments, but how many are actually playing different parts?). Information theory tells us
how much knowing the features reduces uncertainty about the target.

## 2. Scope

**In scope:** a shared FAMD matrix for mixed data, six information checks, reuse of SPEC-02
cross-validated predictions.

**Out of scope:** nonlinear manifold dimension estimates (possible future check), text embedding
spectra (SPEC-06 reuses `info.spectrum` logic).

## 3. Requirements

- **R-04.1** `surveyor.information.famd.build_matrix(ctx)` builds the FAMD-weighted matrix per 4.1
  and caches it (`cache_keys.FAMD_MATRIX`). No third-party FAMD library.
- **R-04.2** The six checks in 4.3 are implemented as specified.
- **R-04.3** Every estimate that depends on sampling (mutual information, parallel analysis)
  reports an uncertainty (resampling interval or permutation threshold).
- **R-04.4** `info.target_information` reuses `cache_keys.CV_PREDICTIONS` from `target.signal`
  and does not refit models.
- **R-04.5** All information checks finish in under 60 s for 50,000 × 100 mixed features
  (`slow` benchmark).

## 4. Design and algorithms

### 4.1 FAMD matrix

Rows: `ctx.sample(information.max_rows=20_000, "information")`. Columns: feature columns of type
numeric (continuous, discrete), categorical (≤ 50 levels) and boolean. Higher-cardinality
categoricals are excluded and listed in `excluded_columns`. The same columns are the features
of `info.relevance` and `info.redundancy` (proposal 0032).

1. Missing values: numeric → median; categorical → its own level `"__missing__"`. Record counts.
2. Numeric columns: standardise to mean 0, standard deviation 1. Constant columns dropped.
3. Each categorical column with levels `k = 1..K`: indicator columns `I_k` (0/1), proportion
   `p_k`. Weighted, centred indicator: `(I_k − p_k) / sqrt(p_k)`. Then multiply the whole block by
   `1 / sqrt(K − 1)` so a categorical column contributes total variance comparable to one
   numeric column. (Standard FAMD weighting: Pagès 2014.)
4. `Z` = horizontal stack. Record `column_groups` mapping each original column to its `Z` columns.
5. SVD: `numpy.linalg.svd(Z, full_matrices=False)` if `min(n, p) <= 2000`; else
   `sklearn.utils.extmath.randomized_svd` with `n_components=min(200, p)`, `random_state` from
   ctx. Eigenvalues `λ_i = s_i² / (n − 1)`.

For purely numeric data this reduces to PCA on the correlation matrix.

### 4.2 Shared quantities

- Explained variance ratios `r_i = λ_i / Σλ`.
- `k90` = smallest k with cumulative `r` ≥ 0.90.
- Effective rank (Roy and Vetterli 2007, applied to the shares of variance): `erank =
  exp(−Σ r_i log r_i)` (proposal 0033). `erank_from = "singular_values"` gives the text of 1.0.0,
  `q_i = s_i / Σ s_j`. The evidence says which one was used in `effective_rank_of`.
- Participation ratio: `PR = (Σ λ_i)² / Σ λ_i²`.
- `p_eff` = number of original feature columns used (not encoded columns).

### 4.3 Checks

All: category `information`. `applies_to` given per check.

#### info.spectrum (v1.0.0) — any, classification, regression, clustering, representation

Reports `erank`, `PR`, `k90`, `p_eff`, `erank_ratio = erank / p_eff`, the first 50 explained
variance ratios, and a scree figure spec.

Score (non-redundancy, low weight in supervised rubrics):
`ramp(erank_ratio, good=0.50, bad=0.10)`.

Summary example: "50 columns behave like about 7 independent directions."
Severity capped at WARN for every task but `representation` (redundancy is rarely fatal there);
FAIL allowed for `representation`. Weight 0.5 in every rubric that has the check (proposal 0032).
Skipped with fewer than two feature columns in the matrix.

#### info.noise_floor (v1.0.0) — any, classification, regression, clustering, representation

How many directions carry structure beyond noise?

1. **Parallel analysis (primary, Horn 1965).** Repeat B = 20 times: permute each column of `Z`
   independently (column groups of a categorical move together), compute the top `min(50, p)`
   eigenvalues. Threshold per index `i`: the 95th percentile of the permuted `λ_i`, taken as
   the smallest of the B values with at least 95% of them at or below it
   (`numpy.percentile(..., method="higher")`, proposal 0032). For B = 20 that is the largest.
   `k_signal` = number of leading `λ_i` above their threshold (stop at the first that is not).
2. **Marchenko–Pastur cross-check.** Normalise eigenvalues so their mean is 1 (σ² = Σλ / p).
   Aspect ratio `γ = p / n`. Upper edge `λ+ = (1 + sqrt(γ))²`. `k_mp` = count of normalised
   eigenvalues > `λ+`. Report both; note that MP assumes independent, light-tailed entries.
3. `signal_share` = Σ of the first `k_signal` eigenvalues / Σλ.

Score:
- clustering and representation: `blend([(ramp(k_signal, good=2, bad=0), 0.5),
  (ramp(signal_share, good=0.5, bad=0.1), 0.5)])`. `k_signal == 0` → FAIL: "no shared structure
  beyond noise".
- any, classification and regression: INFO only (score None); shared structure among features is not
  required for prediction.

Skipped with fewer than two feature columns in the matrix.

#### info.conditioning (v1.0.0) — classification, regression

Multicollinearity, which destabilises linear models.
- Condition number of the standardised numeric block: `κ = s_max / s_min` (numeric columns only;
  skipped with < 2 numeric columns). If `s_min < 1e-12 × s_max`, report `κ = inf` and list exact
  linear dependencies found by a rank-revealing QR (`scipy.linalg.qr(..., pivoting=True)`).
- VIF per numeric feature: diagonal of `pinv(R)` where `R` is the correlation matrix.

Score: `log_ramp(κ, good=30, bad=1000)` (κ = inf → 0). Rubric gives this check weight 1.0 for
regression and 0.5 for classification (`rubric_version` 1.3.0, proposal 0032).
Severity capped at WARN: repeated columns trouble a linear model and leave a tree model alone.
With SPEC-00 rule 7, the check never keeps a verdict from GO (proposal 0035).

Evidence: κ, features with VIF > 10 (sorted), dependency sets. Recommendation: tree models are
largely unaffected; for linear models drop or combine flagged features, or use regularisation.

#### info.relevance (v1.0.0) — classification, regression

How much each feature tells us about the target.
1. Rows: `ctx.sample(10_000, "mi", stratify=target for classification)`.
2. Mutual information with the estimators of `mutual_info_classif` / `mutual_info_regression`,
   computed by `surveyor.information.knn_mi` (ADR-0022) (`n_neighbors=3`,
   `discrete_features` mask for categorical, boolean and discrete-with-≤20-levels columns;
   categorical columns ordinal-encoded), `random_state` from ctx. Units: nats.
3. Normalisations:
   - Linfoot information coefficient `ρ_I = sqrt(1 − exp(−2 I))`, in [0,1); equals |ρ| for
     jointly Gaussian variables.
   - classification only: uncertainty coefficient `U = I / H(Y)` (H(Y) in nats from class
     shares).
4. Significance: permute the target B = 20 times, recompute MI for all features; a feature is
   `relevant` if its MI exceeds the 95th percentile of its permuted MI values (the percentile
   as in `info.noise_floor`: for B = 20 the largest value, so a feature without any relation
   passes in 1 case of 21).
5. Uncertainty (proposal 0030): 20 random halves of the rows, drawn without replacement. The
   estimate is computed on each half. Half the range from the 5th to the 95th percentile of
   those 20 values, divided by sqrt(2), is put on either side of the full-sample estimate and
   cut at 0. That is the 90% interval `mi_interval_90`, given for the 20 features in the
   report. `resample = "bootstrap"` gives the 20 bootstrap resamples of 1.0.0, which this
   estimator can't take: a repeated row looks like a perfect relation to it.

Metrics: `n_relevant`, `relevant_share = n_relevant / n_features`, `max_rho`, top 20 features
(MI, ρ_I, U, interval, relevant flag).

Score: `blend([(ramp(max_rho, good=0.5, bad=0.1), 0.6), (ramp(relevant_share, good=0.3,
bad=0.0), 0.4)])`. Note: MI is univariate, so features that only matter in combination score low
here; `target.signal` covers joint signal.

#### info.redundancy (v1.0.0) — classification, regression, clustering, representation

1. Features: top 50 by relevance (supervised). Without a target, the 50 with the largest spread:
   for a numeric column the share of rows that differ from the most frequent value, for a
   category column its entropy over the largest possible entropy. The evidence then says
   `selected_by: "spread"` (proposal 0032).
2. Pairwise MI on 5,000 rows using the k-NN estimator (`mutual_info_regression` with each feature
   as target in turn for numeric pairs; for categorical–categorical use plug-in MI from the
   contingency table with Miller–Madow correction). Convert to a strength from 0 to 1 (proposal
   0031): for two continuous features the Linfoot coefficient `ρ_I`; for a pair with a discrete
   feature `I / H(discrete feature)`, the share of that feature's entropy that the other one
   explains; for two discrete features `I / min(H_a, H_b)`. Values above 1 from estimation
   error are cut to 1. `discrete_strength = "linfoot"` gives `ρ_I` for every pair, as in 1.0.0,
   which can't pass 0.87 for an exact copy of a yes/no column.
3. Redundant groups: connected components of the graph with edges of strength > 0.90.
4. mRMR ranking (supervised only, Peng et al. 2005): greedily pick features maximising
   `MI(f; Y) − mean_{s∈S} MI(f; s)`; report the first 20.

Score: `ramp(share of features in redundant groups of size ≥ 2, good=0.10, bad=0.60)`.
Weight 0.5; severity capped at WARN.

#### info.target_information (v1.0.0) — classification, regression

An information-theoretic lower bound on how much the features tell us about the target, using
the out-of-fold predictions from `target.signal`. For any predictor, cross-entropy bounds mutual
information from below:

- classification: `H(Y)` from class shares (bits); `CE` = mean out-of-fold log loss of the model
  in bits (probabilities clipped to [1e-6, 1 − 1e-6]). `I_lower = max(0, H(Y) − CE)`.
  `fraction_explained = I_lower / H(Y)`.
  Before the loss is taken, the predicted probabilities `p` of a row are replaced by
  `q ∝ b × (p / b)^(1/T)` (proposal 0034), where `b` is the out-of-fold prediction of the model
  that ignores the features (the class shares) and `T` is one number, the temperature. `T = 1`
  leaves `p` as it is, and a very large `T` gives `b`. For the rows of fold k, `T` is the value
  in [0.25, 100] with the lowest mean log loss on the rows of the other folds. `CE` is the mean
  log loss of `q`. The bound stays valid: any predictive distribution gives a lower bound, and
  no row's label takes part in its own `q`. No model is fitted again (R-04.4). Evidence:
  `calibrated`, `temperature` (the median over the folds), `cross_entropy_as_predicted_bits`.
  `calibrate_predictions = false` gives the text of 1.0.0.
- regression: Gaussian channel bound `I_lower = max(0, 0.5 × log2(Var(y) / MSE_oof))` bits;
  `fraction_explained = 1 − MSE_oof / Var(y)` (equals out-of-fold R², clipped at 0).

Score: `ramp(fraction_explained, good=0.5, bad=0.05)`.
Skipped (with reason) if `target.signal` did not run or errored.

Summary example: "The features carry at least 0.62 of the 0.97 bits of uncertainty in the
target (64%)."

## 5. Configuration

```toml
[information]
max_rows = 20_000
parallel_analysis_reps = 20
mi_rows = 10_000
mi_permutations = 20
mi_bootstrap = 20
redundancy_threshold = 0.90
resample = "half"
discrete_strength = "share_of_entropy"
erank_from = "eigenvalues"
calibrate_predictions = true
```

`resample = "bootstrap"`, `discrete_strength = "linfoot"`, `erank_from = "singular_values"` and
`calibrate_predictions = false` give the method of version 1.0.0. `mi_bootstrap` keeps its name
and is the number of halves.

## 6. Evidence and output schema

As listed per check. Rubric `1.3.0` holds the weights of the information checks: `info.spectrum`
0.5, `info.redundancy` 0.5, `info.conditioning` 1.0 for regression and 0.5 for classification,
`info.relevance` and `info.target_information` 1.0.

## 7. Tests

- FAMD: purely numeric input gives the same eigenvalues as PCA on standardised data (tolerance
  1e-8); a K-level categorical contributes total variance ≈ 1.
- Effective rank of the identity-like isotropic data ≈ p; of rank-1 data ≈ 1.
- `info.spectrum`: `with_redundant(n=20, noise=0.01)` on 5 base features → erank ratio ≤ 0.3.
- `info.noise_floor`: pure independent noise → `k_signal == 0` in ≥ 18 of 20 seeds and never
  above 1 (the test has a level of 1 in 21); 3-factor model plus noise
  (loadings 0.8) → `k_signal == 3` in ≥ 4 of 5 seeds; MP agrees on the factor data.
- `info.conditioning`: exact duplicate column → κ = inf and dependency set found; independent
  columns → κ < 5.
- `info.relevance`: `with_noise_features(n=20)` — noise features are not `relevant` in ≥ 90% of
  cases; true linear features are relevant.
- `info.redundancy`: copies grouped together.
- `info.target_information`: `with_random_labels` → fraction ≈ 0 (score ≤ 0.2); strong signal →
  fraction ≥ 0.5.
- Ladders: label noise 0 → 0.4 on `info.target_information` and `info.relevance` (monotone).

## 8. Calibration additions

Expectations on `breast_cancer` (known highly redundant: expect `info.spectrum` erank ratio
< 0.4 and `info.conditioning` κ > 100). `digits` as `representation` (expect `k_signal ≥ 10`)
belongs to the calibration of SPEC-05, where `survey` takes that task (proposal 0032).

## 9. Concept docs to write

`pca-and-svd.md`, `famd.md`, `effective-rank.md`, `marchenko-pastur.md`, `parallel-analysis.md`,
`condition-number-and-vif.md`, `mutual-information.md`, `cross-entropy-bound.md`, `mrmr.md`.

## 10. Acceptance criteria

- [ ] All checks implemented; FAMD built in-house.
- [ ] Section 7 tests pass.
- [ ] Review packet shows the scree figure and relevance table for `breast_cancer` and `adult`.

## 11. Open questions

- Non-linear structure (for example a curved manifold) is invisible to PCA. A future check could
  add a k-NN intrinsic dimension estimate (Levina–Bickel 2005). Not in 1.0.0.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-24): proposals 0030 to 0035: intervals from half samples, the strength of pairs
  with a category, the percentile of 20 shuffles and other small gaps, the effective rank from
  shares of variance, calibrated predictions for `info.target_information`, and
  `info.conditioning` capped at WARN.
