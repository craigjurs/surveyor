# Silhouette

## In one sentence

The silhouette of a row says whether it sits well inside its own group or on the border to the
next one, and the average over all rows says how cleanly the groups are separated.

## Analogy

At a party, people stand in circles. For each guest, compare how close they stand to their own
circle with how close they stand to the nearest other circle. A guest in the middle of a circle
clearly belongs. A guest half-way between two circles could be in either.

## How Surveyor uses it

For one row, with `a` the mean distance to the rows of its own group and `b` the mean distance
to the rows of the nearest other group:

`s = (b − a) / max(a, b)`

`cluster.structure` runs k-means for 2 to 10 groups and takes the mean silhouette of each
grouping. It reports the best one as `best_silhouette` and its number of groups as
`k_silhouette`. Above 5,000 rows it measures on 5,000 rows drawn at random.

The score is 1 at a silhouette of 0.50 or more and 0 at 0.15 or less. If the [gap
statistic](gap-statistic.md) finds one group, the score is 0.4 at most.

## How to read the number

- **Above 0.7:** tight groups, far apart.
- **0.5 to 0.7:** clear groups.
- **0.25 to 0.5:** groups that overlap. Rows on the borders could go either way.
- **Below 0.25:** no real separation. The grouping cuts through a cloud.
- **Below 0 for a row:** it is closer to another group than to its own.

## Pitfalls

- **A silhouette needs at least two groups,** so it can never say "there are none". Evenly
  spread points cut into ten cells still get a silhouette around 0.2. That is why Surveyor asks
  the gap statistic first.
- **It likes round, compact groups.** Two long, bent groups can be perfectly distinct and score
  low.
- **The mean hides a bad group.** One loose group among four tight ones barely moves it.
- **It grows weaker with many dimensions,** as every distance does.

## Further reading

- Rousseeuw (1987), "Silhouettes: a graphical aid to the interpretation and validation of
  cluster analysis", *Journal of Computational and Applied Mathematics*.
- Reference page: [structure](../checks/cluster.structure.md)
