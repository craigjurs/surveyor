# Sobol sequences

## In one sentence

A Sobol sequence is a recipe for placing points so that they fill a space evenly, without the
clumps and gaps that random points leave.

## Analogy

Seating guests in a hall. Random seating leaves empty rows and crowded corners. An usher who always
fills the largest free gap next keeps the hall evenly filled at every moment.

## How Surveyor uses it

The coverage checks need test points that are spread evenly over the area of the data. They take
them from a scrambled Sobol sequence (`scipy.stats.qmc.Sobol`), so the seed of the survey fixes the
points and the same data gives the same result.

The number of points is always a power of two, because a Sobol sequence is only balanced at those
counts. Surveyor uses `2^m` points with `m` between 10 and 15 (1,024 to 32,768), about four times
the number of rows. If fewer than 256 fall inside the outline of the data, it doubles the number
once.

`coverage.holes`, `coverage.pairwise` and `coverage.stratified` use the points as probes.
`coverage.discrepancy` uses a Sobol set as the example of a very even spread.

## How to read the number

You don't read Sobol points directly. Two fields in the evidence tell you how much to trust what was
measured with them:

- **`n_probes`**: the points drawn.
- **`n_inside`**: the points that fell inside the outline of the data. Shares such as
  `hole_fraction` are counted over these. Below 256 the result is coarse, and the check lowers its
  confidence.

## Pitfalls

- **Even is not the same as realistic.** Probes test every part of the area equally, also parts
  where real cases are rare.
- **In many dimensions most probes miss the data.** The outline fills a tiny part of the cube, so
  `n_inside` gets small.
- **Another seed gives other probes.** Shares move a little, usually in the third decimal. Regions
  can shift at their edges.

## Further reading

- Sobol (1967), "On the distribution of points in a cube and the approximate evaluation of
  integrals", *USSR Computational Mathematics and Mathematical Physics* 7.
- Owen (1998), "Scrambling Sobol' and Niederreiter-Xing points", *Journal of Complexity* 14.
- SciPy manual: [quasi-Monte Carlo](https://docs.scipy.org/doc/scipy/reference/stats.qmc.html)
