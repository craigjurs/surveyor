# Coverage holes

## In one sentence

A coverage hole is a region inside the range of the data where there are no rows, so a model has
nothing to learn from there.

## Analogy

Weather stations spread over a country. If no station stands within 200 km of a valley, the
forecast for that valley is a guess, even though the valley lies well inside the borders.

## How Surveyor uses it

The coverage checks first put the numeric features on a common scale from 0 to 1. With more than 8
features they reduce them to at most 8 combined dimensions (principal components) that keep 90% of
the variation where they can.

`coverage.holes` then does three things:

1. It measures the usual distance from a row to its nearest neighbour. The ruler `tau` is 1.5 times
   the 95th percentile of those distances.
2. It draws the outline of the data: a shape made from 256 directions that leaves out the extreme
   1% on each side. Empty corners outside that outline don't count.
3. It drops evenly spaced test points (see [Sobol sequences](sobol-sequences.md)) inside the
   outline. A test point that is farther than `tau` from every row is in a hole.

`hole_fraction` is the share of test points in a hole. Neighbouring hole points are grouped into
regions, and each region is reported with its centre and its range in the original units.

`coverage.pairwise` does the same for two features at a time. `coverage.stratified` does it inside
each group. `coverage.density` looks at the opposite problem: rows piled into a small part of the
area.

## How to read the number

A `hole_fraction` of 0.10 means that 10% of the area inside the outline has no row nearby. 0.02 or
less scores 1. 0.25 or more scores 0.

- **Read the regions, not only the fraction.** "No rows with age 40 to 55 and income above 150,000"
  is something you can act on.
- **`volume_share`** of a region is its share of the area inside the outline.
- **Check `dimension` and `pca_used`.** With principal components the ranges are in component
  units, and `top_loadings` names the features behind each component.

## Pitfalls

- **Some holes are impossible cases.** No one has 30 years of experience at age 25. Decide with
  someone who knows the subject whether an empty region can occur in use.
- **Small holes vanish when there are many features.** The ruler grows with every feature, so a
  hole in two features can go unseen in eight. `coverage.pairwise` exists for this
  (see [the curse of dimensionality](curse-of-dimensionality.md)).
- **Columns that take few values look full of holes.** A column with values 1, 2 and 3 has nothing
  between them by design.
- **A hole says nothing about how often such cases occur in use.** It may not matter. Compare with
  the data the model will meet: `coverage.reference`.

## Further reading

- Lekivetz and Jones (2015), "Fast flexible space-filling designs for nonrectangular regions",
  *Quality and Reliability Engineering International* 31.
- Reference pages: [holes](../checks/coverage.holes.md), [pairwise](../checks/coverage.pairwise.md),
  [stratified](../checks/coverage.stratified.md), [density](../checks/coverage.density.md)
