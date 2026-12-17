---
spec_id: SPEC-04
title: Information - spectrum, noise floor, conditioning and mutual information
version: 1.0.0
status: Approved
depends_on: [SPEC-00@^1, SPEC-01@^1, SPEC-02@^1]
last_updated: 2026-12-12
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
  reports an uncertainty (bootstrap interval or permutation threshold).
- **R-04.4** `info.target_information` reuses `cache_keys.CV_PREDICTIONS` from `target.signal`
  and does not refit models.
- **R-04.5** All information checks finish in under 60 s for 50,000 × 100 mixed features
  (`slow` benchmark).

## 4. Design and algorithms

### 4.1 FAMD matrix

Rows: `ctx.sample(information.max_rows=20_000, "information")`. Columns: feature columns of type
numeric (continuous, discrete), categorical (≤ 50 levels) and boolean. Higher-cardinality
categoricals are excluded and listed.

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
- Effective rank (Roy and Vetterli 2007): `q_i = s_i / Σ s_j`, `erank = exp(−Σ q_i log q_i)`.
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
Severity capped at WARN for classification and regression (redundancy is rarely fatal there);
FAIL allowed for `representation`.

#### info.noise_floor (v1.0.0) — any, classification, regression, clustering, representation

How many directions carry structure beyond noise?

1. **Parallel analysis (primary, Horn 1965).** Repeat B = 20 times: permute each column of `Z`
   independently (column groups of a categorical move together), compute the top `min(50, p)`
   eigenvalues. Threshold per index `i`: the 95th percentile of the permuted `λ_i`.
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

#### info.conditioning (v1.0.0) — classification, regression

Multicollinearity, which destabilises linear models.
- Condition number of the standardised numeric block: `κ = s_max / s_min` (numeric columns only;
  skipped with < 2 numeric columns). If `s_min < 1e-12 × s_max`, report `κ = inf` and list exact
  linear dependencies found by a rank-revealing QR (`scipy.linalg.qr(..., pivoting=True)`).
- VIF per numeric feature: diagonal of `pinv(R)` where `R` is the correlation matrix.

Score: `log_ramp(κ, good=30, bad=1000)` (κ = inf → 0). Rubric gives this check weight 1.0 for
regression and 0.5 for classification (MINOR rubric update, `rubric_version` → 1.1.0).

Evidence: κ, features with VIF > 10 (sorted), dependency sets. Recommendation: tree models are
largely unaffected; for linear models drop or combine flagged features, or use regularisation.

#### info.relevance (v1.0.0) — classification, regression

How much each feature tells us about the target.
1. Rows: `ctx.sample(10_000, "mi", stratify=target for classification)`.
2. Mutual information with `mutual_info_classif` / `mutual_info_regression` (`n_neighbors=3`,
   `discrete_features` mask for categorical, boolean and discrete-with-≤20-levels columns;
   categorical columns ordinal-encoded), `random_state` from ctx. Units: nats.
3. Normalisations:
   - Linfoot information coefficient `ρ_I = sqrt(1 − exp(−2 I))`, in [0,1); equals |ρ| for
     jointly Gaussian variables.
   - classification only: uncertainty coefficient `U = I / H(Y)` (H(Y) in nats from class
     shares).
4. Significance: permute the target B = 20 times, recompute MI for all features; a feature is
   `relevant` if its MI exceeds the 95th percentile of its permuted MI values.
5. Uncertainty: 20 bootstrap resamples (of the 10,000 rows) → 90% interval for each feature's MI.

Metrics: `n_relevant`, `relevant_share = n_relevant / n_features`, `max_rho`, top 20 features
(MI, ρ_I, U, interval, relevant flag).

Score: `blend([(ramp(max_rho, good=0.5, bad=0.1), 0.6), (ramp(relevant_share, good=0.3,
bad=0.0), 0.4)])`. Note: MI is univariate, so features that only matter in combination score low
here; `target.signal` covers joint signal.

#### info.redundancy (v1.0.0) — classification, regression, clustering, representation

1. Features: top 50 by relevance (supervised) or by variance (unsupervised).
2. Pairwise MI on 5,000 rows using the k-NN estimator (`mutual_info_regression` with each feature
   as target in turn for numeric pairs; for categorical–categorical use plug-in MI from the
   contingency table with Miller–Madow correction). Convert to `ρ_I`.
3. Redundant groups: connected components of the graph with edges `ρ_I > 0.90`.
4. mRMR ranking (supervised only, Peng et al. 2005): greedily pick features maximising
   `MI(f; Y) − mean_{s∈S} MI(f; s)`; report the first 20.

Score: `ramp(share of features in redundant groups of size ≥ 2, good=0.10, bad=0.60)`.
Low weight; severity capped at WARN.

#### info.target_information (v1.0.0) — classification, regression

An information-theoretic lower bound on how much the features tell us about the target, using
the out-of-fold predictions from `target.signal`. For any predictor, cross-entropy bounds mutual
information from below:

- classification: `H(Y)` from class shares (bits); `CE` = mean out-of-fold log loss of the model
  in bits (probabilities clipped to [1e-6, 1 − 1e-6]). `I_lower = max(0, H(Y) − CE)`.
  `fraction_explained = I_lower / H(Y)`.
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
```

## 6. Evidence and output schema

As listed per check. Rubric moves to `1.1.0` for the conditioning weights above.

## 7. Tests

- FAMD: purely numeric input gives the same eigenvalues as PCA on standardised data (tolerance
  1e-8); a K-level categorical contributes total variance ≈ 1.
- Effective rank of the identity-like isotropic data ≈ p; of rank-1 data ≈ 1.
- `info.spectrum`: `with_redundant(n=20, noise=0.01)` on 5 base features → erank ratio ≤ 0.3.
- `info.noise_floor`: pure independent noise → `k_signal == 0`; 3-factor model plus noise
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
< 0.4 and `info.conditioning` κ > 100) and `digits` as `representation` (expect `k_signal ≥ 10`).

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
