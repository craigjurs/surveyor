# Hopkins statistic

## In one sentence

The Hopkins statistic says whether the rows of a table bunch together or are spread about as
evenly as scattered points would be.

## Analogy

Drop a pin on a map of a country at random and measure how far it is to the nearest house. Then
start from a house and measure how far it is to the next house. If people live in towns, the
pin usually lands in empty land, far from any house, while a house has a neighbour next door.
If houses are spread evenly, the two distances are about the same.

## How Surveyor uses it

`cluster.tendency` computes the statistic on the same numbers that the coverage checks use (see
[coverage holes](coverage-holes.md)), or on [FAMD](famd.md) scores when the table has
categories.

1. It places `m` probe points in the region the data covers, with a [Sobol
   sequence](sobol-sequences.md). `m` is a tenth of the rows, 500 at most.
2. For each probe it takes the distance to the nearest row: `u`.
3. For `m` rows drawn at random it takes the distance to the nearest other row: `w`.
4. `H = Σ u^d / (Σ u^d + Σ w^d)`, where `d` is the number of dimensions.

It repeats this ten times with new rows and probes and reports the mean as `hopkins` and the
spread as `hopkins_std`. The score is 1 at `H` of 0.75 or more and 0 at 0.55 or less.

Probes are placed only inside the region that holds data, not in the whole bounding box. A
table shaped like a banana has much empty box around it, and probes out there would make any
data look grouped.

## How to read the number

- **Near 0.5:** no tendency to group. The rows look like evenly scattered points.
- **Above 0.75:** the rows bunch. Looking for groups is reasonable.
- **Near 1:** tight bunches with empty space between them.
- **Below 0.3:** the rows are spaced more regularly than chance, like trees in an orchard.

## Pitfalls

- **It says "not even", not "has groups".** One dense lump with a thin halo scores high too. The
  count of groups is the job of `cluster.structure`.
- **It can't say how many groups there are.**
- **Many dimensions weaken it.** Distances grow alike as columns are added (see [curse of
  dimensionality](curse-of-dimensionality.md)), so Surveyor reduces the table first.
- **Scale matters.** A column in grams next to one in tonnes would decide every distance.
  Surveyor puts columns on a common scale before it measures.

## Further reading

- Hopkins and Skellam (1954), "A new method for determining the type of distribution of plant
  individuals", *Annals of Botany*.
- Banerjee and Davé (2004), "Validating clusters using the Hopkins statistic", *IEEE
  International Conference on Fuzzy Systems*.
- Reference page: [tendency](../checks/cluster.tendency.md)
