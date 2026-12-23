# Discrepancy

## In one sentence

Discrepancy is one number for how unevenly a set of points fills a box: 0 for a perfectly even
spread, larger for clumps and gaps.

## Analogy

Sprinkling sugar on a cake. Discrepancy asks whether every slice, however you cut it, gets its fair
share of the sugar.

## How Surveyor uses it

`coverage.discrepancy` computes the centred L2 discrepancy of the rows in the coverage space
(`scipy.stats.qmc.discrepancy`, method `"CD"`), on at most 2,000 rows.

The number alone is hard to judge, because it depends on the number of rows and of dimensions. So
the check computes it for two more sets of the same size: random uniform points (`D_unif`) and a
Sobol set (`D_sobol`). The result is `ratio`, the discrepancy of the data over that of the random
points.

A ratio of 2 or less scores 1. A ratio of 50 or more scores 0. The check never fails a dataset:
its severity stops at a warning and its confidence is 0.5.

## How to read the number

- **Ratio near 1:** the rows fill the range as evenly as random points would. This is rare outside
  designed experiments.
- **Ratio of 10 to 1,000:** normal for real data. Real features bunch around typical values.
- **Compare two versions of one dataset.** The ratio is most useful to see whether a new sample is
  more or less even than the last one.

## Pitfalls

- **Uneven isn't wrong.** A bell-shaped feature gives a high ratio and is perfectly usable. Read
  this check together with `coverage.holes`, which asks the question that matters: is any part
  empty?
- **It looks at the whole box.** Empty corners that no real case could reach count against the
  data here. `coverage.holes` leaves them out.
- **It gets weaker with many dimensions.** In 8 dimensions nearly every dataset looks uneven.

## Further reading

- Hickernell (1998), "A generalized discrepancy and quadrature error bound", *Mathematics of
  Computation* 67.
- Fang, Li and Sudjianto (2006), *Design and Modeling for Computer Experiments*, chapter 3.
- Reference page: [discrepancy](../checks/coverage.discrepancy.md)
