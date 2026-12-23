# Category combinations

## In one sentence

A dataset can have plenty of rows for every category and still have none for a combination of two
that should be common.

## Analogy

A shop sells shirts in four sizes and four colours. Every size sells well and every colour sells
well, yet the sales records hold no large red shirt. Either it was never in stock, or something
went wrong in the records.

## How Surveyor uses it

`coverage.categorical` looks at the category features (up to 50 values each) and, for
classification, the classes.

- **Rare values.** A category with fewer than 30 rows (`coverage.min_cell`) is listed in
  `rare_levels`.
- **Unexpected gaps.** For every two columns it computes how many rows each combination would have
  if the two columns were unrelated: the share of one times the share of the other times the number
  of rows. A combination that should have at least 60 rows (twice `coverage.min_cell`) and has fewer
  than 30 is an unexpected gap.
- **All columns together.** `n_empty_combinations` counts the combinations of all category columns
  that don't occur at all, when there are few enough to count.

The score has two parts. 70% comes from `gap_rate`, the share of unexpected gaps among the
combinations that could be judged: 0.02 or less scores 1, and 0.30 or more scores 0. 30% comes from
the share of values that sit in rare categories: 0.02 or less scores 1, and 0.20 or more scores 0.

## How to read the number

"`size = L` with `colour = red` has 0 rows, where about 185 would be expected" means: from how
common L and red each are, you would expect about 185 such rows.

- **`expected_rows`** is what unrelated columns would give. It is an estimate, not a promise.
- **`gap_rate` of 0.06** means that 6% of the combinations that should be common are missing or
  nearly missing.
- Categories with fewer than 5 rows appear as `<rare>`, so the report can't single out a person.

## Pitfalls

- **Some gaps are impossible combinations.** "Pregnant" with "male", or a product that isn't sold
  in a country. The check can't know this. Someone who knows the subject must sort the list.
- **Related columns give many gaps by design.** City and country, or job and education. Expect a
  long list there and read it with that in mind.
- **A model fails silently on a missing combination.** It will still give an answer for a large red
  shirt, pieced together from "large" and "red".
- **Numbers that are really categories** (a class from 1 to 3) are only counted here when
  `coverage.counted_levels` is set.

## Further reading

- Agresti (2013), *Categorical Data Analysis*, 3rd edition, chapter 2 (independence in two-way
  tables).
- Reference pages: [categorical](../checks/coverage.categorical.md),
  [stratified](../checks/coverage.stratified.md)
