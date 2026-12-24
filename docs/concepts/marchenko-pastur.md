# The Marchenko-Pastur edge

## In one sentence

For a table of independent noise, the Marchenko-Pastur law says how large the largest eigenvalue
can get, so any eigenvalue above that edge points to real structure.

## Analogy

The height of waves on a windless lake. Physics says how high ripples alone can be. A wave above
that height was made by something.

## How Surveyor uses it

`info.noise_floor` uses it as a cross-check on [parallel analysis](parallel-analysis.md). With
`n` rows and `p` encoded columns of equal variance, the eigenvalues of pure noise, divided by
that variance, stay below

`edge = (1 + sqrt(p / n))²`

The check divides the eigenvalues by their mean and counts those above the edge:
`k_marchenko_pastur`. The edge itself is in `marchenko_pastur_edge`.

Only `k_signal` from parallel analysis is scored.

## How to read the number

- **Both counts agree:** the number of shared directions is well founded.
- **Marchenko-Pastur finds more:** often heavy tails or category columns, which break its
  assumptions.
- **Marchenko-Pastur finds fewer:** one or two very strong directions raise the mean eigenvalue
  and hide weaker ones.

## Pitfalls

- **It assumes independent entries without heavy tails.** Indicator columns of one category
  column are never independent of each other.
- **It is a limit for large tables.** With few rows and columns the largest noise eigenvalue
  scatters around the edge.

## Further reading

- Marchenko and Pastur (1967), "Distribution of eigenvalues for some sets of random matrices",
  *Mathematics of the USSR-Sbornik* 1.
- Gavish and Donoho (2014), "The optimal hard threshold for singular values is 4/√3", *IEEE
  Transactions on Information Theory* 60.
- Reference page: [noise floor](../checks/info.noise_floor.md)
