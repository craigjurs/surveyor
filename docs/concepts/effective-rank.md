# Effective rank

## In one sentence

The effective rank is the number of directions a dataset behaves as if it had, counting a strong
direction fully and a weak one only in part.

## Analogy

An orchestra of 50 instruments. If all play the same melody, you hear one part. If each plays
its own, you hear 50. The effective rank counts the parts you can hear.

## How Surveyor uses it

`info.spectrum` takes the share of the variance in each direction, `r_i` (see
[PCA and SVD](pca-and-svd.md)), and computes

- **effective rank** `= exp(−Σ r_i ln r_i)`, the exponential of the entropy of the shares
  (Roy and Vetterli 2007). With `p` equal shares it is `p`. With one share of 1 it is 1.
- **participation ratio** `= (Σ λ_i)² / Σ λ_i²`. It answers the same question and leans more
  towards the largest directions, so it is the smaller of the two.
- **`erank_ratio`** `= effective rank / p_eff`, where `p_eff` is the number of feature columns.

The score is 1 at a ratio of 0.50 or more and 0 at 0.10 or less. For classification and
regression the check never does worse than a warning.

The setting `information.erank_from = "singular_values"` takes the shares of the singular values
instead of the eigenvalues. That counts weak directions for more.

## How to read the number

- **Ratio near 1:** nearly every column brings something of its own.
- **Ratio of 0.2:** five columns for every independent idea. Much is repeated.
- **Summary line:** "30 columns behave like about 7 independent directions."

## Pitfalls

- **Repeats aren't always waste.** Several noisy measurements of one thing, taken together,
  measure it better than one.
- **It is no count of useful features.** A direction can be strong and say nothing about the
  target. `info.relevance` looks at that.
- **Straight lines only**, as for PCA.

## Further reading

- Roy and Vetterli (2007), "The effective rank: a measure of effective dimensionality", *15th
  European Signal Processing Conference*.
- Reference page: [spectrum](../checks/info.spectrum.md)
