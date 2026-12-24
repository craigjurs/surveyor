# Cluster stability

## In one sentence

A grouping is stable when you get the same groups again from a different part of the same data.

## Analogy

Ask two surveyors to draw the borders of the regions of a country, each with a different 80% of
the villages. If the country has real regions, their maps agree. If it doesn't, each draws
lines wherever their villages happen to lie, and the maps differ.

## How Surveyor uses it

`cluster.stability` takes the number of groups from `cluster.structure`: `k_gap`, or
`k_silhouette` when the gap statistic found one group.

1. It draws two subsamples of 80% of the rows.
2. It runs k-means on each.
3. On the rows that both subsamples hold, it compares the two groupings with the **adjusted
   Rand index** (ARI).
4. It repeats this for 10 pairs (`[clustering] bootstrap`) and reports `mean_ari`, `min_ari`
   and `ari_std`.

The ARI looks at every pair of rows and asks whether both groupings agree on "same group" or
"different groups". It is 1 for identical groupings and about 0 for groupings that agree only
as much as chance would. The names of the groups don't matter.

The score is 1 at a mean ARI of 0.80 or more and 0 at 0.40 or less. When the gap statistic
found one group, the score is 0.4 at most, and the summary says so.

Above 10,000 rows the subsamples are drawn from 10,000 rows.

## How to read the number

- **Above 0.9:** the same groups every time.
- **0.8 to 0.9:** the same groups, with some rows on the borders changing sides.
- **0.4 to 0.8:** the groups shift with the sample. Don't build a decision on them yet.
- **Below 0.4:** a different grouping every time.

## Pitfalls

- **Stable is not the same as real.** Points spread evenly in a long rectangle are cut in half
  the same way every time. That is why the score is capped when no groups were found.
- **Stable at the wrong count.** Six real groups asked for as three can merge in a stable way.
- **Subsamples of the same table share its flaws.** Stability says nothing about new data
  collected in another way.

## Further reading

- Hubert and Arabie (1985), "Comparing partitions", *Journal of Classification*.
- Ben-Hur, Elisseeff and Guyon (2002), "A stability based method for discovering structure in
  clustered data", *Pacific Symposium on Biocomputing*.
- Reference page: [stability](../checks/cluster.stability.md)
