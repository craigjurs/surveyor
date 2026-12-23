# The curse of dimensionality

## In one sentence

Every feature you add multiplies the space the data has to fill, so the same number of rows covers
it more and more thinly.

## Analogy

Ten lamps light a corridor well. The same ten lamps in a large hall leave most of it dark, and in a
ten-storey building you would hardly find them.

## How Surveyor uses it

To cover one feature at 10 levels you need 10 rows. Two features need 100, three need 1,000, and
eight need 100 million. No real dataset fills such a space, so the coverage checks are built around
that fact:

- **At most 8 dimensions.** With more numeric features, the checks combine them into principal
  components (`coverage.max_dims`).
- **A ruler that fits the data.** A hole is measured against the usual distance between
  neighbouring rows, which grows with the number of dimensions.
- **Lower confidence in higher dimensions.** `coverage.holes` reports confidence 1.0 up to 6
  dimensions and 0.75 from 7. It drops to 0.5 when the components keep less than 80% of the
  variation or when few probes fall inside the data.
- **A look at pairs.** `coverage.pairwise` checks two features at a time, where rows are dense
  enough to see small holes.

## How to read the number

Look at `dimension`, `pca_used` and `explained_variance` in the evidence of every coverage check.

- **`dimension` 2 to 6:** holes and dense regions mean what they say.
- **`dimension` 7 or 8:** only large empty regions are found. A clean result doesn't prove that
  small ones are absent.
- **`explained_variance` below 0.8:** part of the data is not in the picture at all.

## Pitfalls

- **More features can hide problems.** A hole in two features that is plain at `dimension` 2 can
  vanish at `dimension` 8. Read `coverage.pairwise` next to `coverage.holes`.
- **Rows per feature is a poor guide here.** 10,000 rows sound like a lot. In 8 dimensions that is
  about 3 levels per feature.
- **Distance loses meaning.** In many dimensions every row is about equally far from every other,
  so "near" and "far" separate less clearly.

## Further reading

- Bellman (1961), *Adaptive Control Processes*, where the term comes from.
- Hastie, Tibshirani and Friedman (2009), *The Elements of Statistical Learning*, section 2.5.
- Beyer and others (1999), "When is 'nearest neighbor' meaningful?", *ICDT '99*.
