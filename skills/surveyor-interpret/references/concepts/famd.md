# FAMD: one scale for numbers and categories

## In one sentence

Factor analysis of mixed data (FAMD) turns numeric and category columns into one matrix in which
every original column counts about the same, so that PCA can look at all of them together.

## Analogy

A choir with soloists and sections. Each section has several voices, but the conductor balances
it so that a section is as loud as one soloist, not as loud as its number of singers.

## How Surveyor uses it

`surveyor.information.famd.build_matrix` builds the matrix once per survey, on at most
`information.max_rows` rows (20,000):

1. **Numeric columns:** a missing value becomes the median. The column is then standardised to
   mean 0 and standard deviation 1. A column with one value only is dropped.
2. **Category and yes/no columns:** each level becomes a 0/1 indicator column. Missing values
   are a level of their own. An indicator with share `p` of ones becomes
   `(indicator − p) / sqrt(p)`, and the whole block is divided by `sqrt(K − 1)` for `K` levels.
   The block then has a total variance of about 1, like one numeric column.
3. Category columns with more than 50 levels are left out and listed in `excluded_columns`.

With numeric columns only, this is PCA on the correlation matrix.

## How to read the number

The evidence of the information checks says what went in: `n_numeric`, `n_categorical`,
`n_encoded_columns` (the width of the matrix), `imputed_values` and `excluded_columns`.
`p_eff` is the number of original columns, which is what the effective rank is compared with.

## Pitfalls

- **A rare level gets a large weight.** Dividing by `sqrt(p)` makes a level with few rows count
  as much as a common one. This is by design, and it makes rare levels visible.
- **A category column with K levels fills K − 1 directions.** So the effective rank can be
  larger than the number of original columns.
- **Median filling hides missingness.** `quality.missing` is the check that looks at it.

## Further reading

- Pagès (2014), *Multiple Factor Analysis by Example Using R*, chapter 3.
- Reference page: [spectrum](../checks/info.spectrum.md)
