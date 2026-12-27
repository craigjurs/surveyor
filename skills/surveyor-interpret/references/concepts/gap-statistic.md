# Gap statistic

## In one sentence

The gap statistic picks the number of groups by asking how much tighter the groups in your data
are than the "groups" a method finds in data that has none.

## Analogy

Sort a shuffled deck of cards into four piles by any rule and each pile is a bit more alike than
the whole deck, because sorting always does that. The question is whether your piles are more
alike than piles made from a deck with no suits at all. The gap is that difference.

## How Surveyor uses it

`cluster.structure` runs k-means for 1 to 10 groups (`[clustering] k_max`).

1. For each `k` it measures how tight the groups are: `W_k`, the sum of squared distances from
   each row to the centre of its group.
2. It draws 10 reference sets of evenly spread points in the region the data covers
   (`[clustering] bootstrap`), clusters each in the same way and measures their `W_k`.
3. `Gap(k) = mean of log W_k(reference) − log W_k(data)`.
4. `k_gap` is the smallest `k` where `Gap(k) ≥ Gap(k+1) − s(k+1)`, with `s` the spread of the
   reference values. In words: the first `k` after which one more group brings no gain beyond
   what chance explains.

`k = 1` is a possible answer, and it means "no groups". Then the score of `cluster.structure`
is 0.4 at most, however well the best split looks by its [silhouette](silhouette.md).

On tables of more than 2,000 rows the gap is computed on 2,000 rows drawn at random.

## How to read the number

- **`k_gap = 1`:** the data is no more grouped than evenly spread points.
- **`k_gap = 4`:** four groups, and a fifth adds nothing that chance wouldn't.
- **The per-k table** shows `gap` and its spread for every `k`. A gap that keeps rising to the
  last `k` means that 10 was not enough, or that the groups have groups inside them.

## Pitfalls

- **The reference decides the answer.** Evenly spread points in the whole bounding box make
  almost any data look grouped. Surveyor draws them only where the data is.
- **It favours round groups of similar size,** because k-means does.
- **Groups inside groups** give the smaller count. Three towns of two districts each come out
  as three.
- **It is one of three counts.** The report also gives the count by silhouette and by BIC.
  Trust the count more when they agree.

## Further reading

- Tibshirani, Walther and Hastie (2001), "Estimating the number of clusters in a data set via
  the gap statistic", *Journal of the Royal Statistical Society B*.
- Reference page: [structure](../checks/cluster.structure.md)
