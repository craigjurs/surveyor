---
proposal: 0033
title: The effective rank is computed from the shares of variance
affects: [SPEC-04@1.0.0 (now 1.1.0), section 4.2, section 5, section 8]
status: Accepted
date: 2026-12-23
---
## Problem

Section 4.2 defines the effective rank from the singular values: `q_i = s_i / Σ s_j`,
`erank = exp(-Σ q_i log q_i)`. Section 8 expects an `erank_ratio` below 0.4 for breast cancer,
"known highly redundant". With the formula as written, breast cancer gives 16.76 of 30, a ratio
of 0.56. The spec contradicts itself.

The reason: a singular value is the square root of a variance. Taking shares of square roots
flattens the spectrum, so weak directions count for much more than their share of the variance.
The same section reports `explained_variance_ratios`, `k90` and the participation ratio, all in
terms of variance. The effective rank is then the only number on another scale.

## Proposed change (exact new text or formula)

SPEC-04, section 4.2:

> Effective rank (Roy and Vetterli 2007, applied to the shares of variance):
> `r_i = λ_i / Σ λ_j` with `λ_i = s_i² / (n - 1)`, `erank = exp(-Σ r_i log r_i)`.

Section 5 gets `erank_from = "eigenvalues"` (other value: `"singular_values"`, the text of
1.0.0). The evidence says which one was used in `effective_rank_of`.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR: a formula changes before any release has shown its number, and a setting keeps
the old one.

## Evidence (test output, calibration numbers, references)

Effective rank, with the ratio to the number of columns in brackets:

| Dataset | Columns | From singular values | From eigenvalues |
|---|---|---|---|
| breast_cancer | 30 | 16.76 (0.56) | 6.62 (0.22) |
| wine | 13 | 11.18 (0.86) | 7.39 (0.57) |
| diabetes | 10 | 8.38 (0.84) | 6.15 (0.62) |

- Breast cancer has a participation ratio of 3.98 and a `k90` of 7. It has 10 measurements,
  each given as mean, standard error and worst value. Seven directions hold 90% of the
  variance. "About 7 independent directions" fits that. "About 17" does not.
- Both test cases of section 7 hold either way: even data gives `p`, one direction gives 1.
- Roy and Vetterli define the effective rank on singular values of a matrix. Applied to a
  covariance matrix, whose singular values are the eigenvalues, it is the formula proposed
  here.
