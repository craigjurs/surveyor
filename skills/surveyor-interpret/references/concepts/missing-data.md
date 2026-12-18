# Missing data

## In one sentence

How much is missing matters, and why it's missing matters more.

## Analogy

You send out a customer survey and 30% of people skip the question about satisfaction. If the skips
are random, you've lost some precision. If the unhappy customers are the ones who skipped, the
average you compute is wrong, and more surveys with the same gap won't fix it.

## How Surveyor uses it

Statisticians sort gaps into three kinds:

| Kind | In plain words | Example |
|---|---|---|
| MCAR, missing completely at random | Nothing predicts the gap | A sensor drops 1 reading in 50 |
| MAR, missing at random | Another column you have predicts it | Younger customers skip the income question |
| MNAR, missing not at random | The hidden value itself predicts it | People with high incomes skip the income question |

`quality.missing` measures the amount directly. 60% of its score comes from the share of empty
cells: 2% or less scores 1, and 30% or more scores 0. The other 40% comes from the share of columns
that are more than half empty.

It then looks for MAR. For each column with gaps, it asks whether another column differs between the
rows with a gap and the rows without. Links of 0.30 or stronger are listed in the report as
`informative_pairs`. They don't change the score.

## How to read the number

A `cell_rate` of 0.10 means that one cell in ten is empty. `row_rate` is often much higher: with 20
columns that are each 5% empty at random, 64% of the rows have at least one gap. That is why
"just drop the incomplete rows" can throw away most of a dataset.

An informative pair such as `income` related to `age` at 0.45 says the gaps in income aren't
random. Fill them in with a value and add a yes/no column that says "this was missing", so the model
can use the pattern.

## Pitfalls

- **No test can find MNAR.** The evidence is in the values you don't have. Ask whoever collected the
  data.
- **A gap isn't always an error.** An empty `cancelled_on` means the customer is still with you.
- **Some gaps are in disguise.** Surveyor reads `NA`, `null`, `-`, `?` and similar markers as missing.
  `-999` and `unknown` look like values. Add them to `io.na_values` in the configuration, which
  replaces the standard list.
- **A clean result is only about the columns checked.** The search covers the 50 columns with the
  most gaps, and reports the 20 strongest links.

## Further reading

- Rubin, D. B. (1976), "Inference and missing data", *Biometrika* 63(3). The source of the three
  kinds.
- van Buuren, S., *Flexible Imputation of Missing Data*, a free online book.
- [Reference page for the check](../checks/quality.missing.md)
