# Category gaps

## When to use

`coverage.categorical` did not pass: some categories have few rows, or combinations of two
categories that should be common are missing. The evidence lists them in `rare_levels` and
`unexpected_gaps`, each gap with its `rows` and `expected_rows`.

## Questions to answer

1. Which missing combinations are impossible, and which could occur in use?
2. Are the two columns related by nature (city and country), so that gaps are expected?
3. Are the rare categories real, or spelling variants and codes of a larger one?
4. For classification: is a class missing for some category?

## Steps

Rebuild the table for one pair of columns from the report.

```python
import pandas as pd
df = pd.read_csv(DATA)
a, b = "region", "product"                                    # `columns` of one gap
table = pd.crosstab(df[a], df[b])
expected = table.sum(1).to_frame().dot(table.sum(0).to_frame().T) / len(df)
gaps = (expected >= 60) & (table < 30)                        # the rule of the check
table.where(gaps).stack()                                     # observed rows in the gaps
```

How related are the two columns? Many gaps in a strongly related pair are by design.

```python
(table > 0).mean().mean()                                     # share of combinations that occur
df.groupby(a)[b].nunique().describe()                         # values of b seen for each a
```

Look at the rare categories:

```python
counts = df[a].value_counts()
counts[counts < 30]                                           # compare with `rare_levels`
df[a].str.strip().str.lower().nunique(), df[a].nunique()      # variants of one name?
```

Categories shown as `<rare>` in the report have fewer than 5 rows. Count them, and don't quote
their names in the write-up.

## What to report

- The gaps that can occur in use, each with observed and expected rows (the expected number is from
  the report; your table is exploratory).
- The gaps you set aside as impossible or by design, in one sentence.
- Rare categories that are variants of a larger one, and the number that are truly rare.
- For classification: categories in which a class has no rows.

## Fix options

- **Record impossible combinations.** Nothing to fix. Note them so the next reader doesn't ask.
- **Collect rows for the gaps that matter.** The gap names exactly what to ask for.
- **Merge spelling variants** into one category. Needs a rule you can also apply in use.
- **Group rare categories** into "other". Right when they are too many to collect for. The model
  then treats them alike.
- **Limit where the model is used.** Have the application flag a combination that the training
  data did not hold.
- **Don't copy rows into a gap.** Copies give the model false confidence there.

## Stop when

Every gap in `unexpected_gaps` is sorted into "can occur" or "by design", and the rare categories
have one decision. Don't go through combinations the check did not list.
