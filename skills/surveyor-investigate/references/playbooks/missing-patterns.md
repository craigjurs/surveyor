# Missing patterns

## When to use

`quality.missing` did not pass: many cells are empty, some columns are mostly empty, or the
evidence lists `informative_pairs` (the fact that a value is missing is related to another column).

## Questions to answer

1. Which columns carry most of the missing cells? The evidence field `columns` lists the rate for
   each one.
2. Are values missing together (the same rows across several columns) or independently?
3. Is missingness related to the target, to time, or to a group such as a region or a source system?
4. Is there a known reason: a field added later, an optional form field, a join that found no match,
   "not applicable" stored as empty?

## Steps

Look at rates and co-occurrence, not at rows.

```python
import pandas as pd
df = pd.read_csv(DATA)
miss = df.isna()
miss.mean().sort_values(ascending=False).head(15)            # rate for each column
miss.loc[:, miss.any()].corr().round(2)                       # which columns go missing together
miss.sum(axis=1).value_counts().sort_index()                  # empty cells per row
```

Relate missingness to the target and to time:

```python
col = "income"
df.groupby(miss[col])[TARGET].agg(["mean", "size"])           # does the target differ when col is missing?
df.groupby(pd.to_datetime(df[TIME]).dt.to_period("M"))[col].apply(lambda s: s.isna().mean())
df.groupby(GROUP)[col].apply(lambda s: s.isna().mean()).sort_values()
```

A step change over time usually means the field did not exist before a date. A rate that differs
strongly by group usually means one source does not record the field.

## What to report

- A table of the columns with the highest missing rate (exploratory).
- Which columns go missing together, as groups of column names.
- For each important column: whether missingness is related to the target, to time or to a group,
  with the rates that show it.
- The likely reason, stated as a hypothesis for the person to confirm.

## Fix options

- **Leave it and use a model that handles missing values** (gradient boosted trees do). Lowest risk.
  Wrong when the deployed model will see a different missing pattern than the training data.
- **Add an indicator column** ("was `income` missing?") and fill the value. Keeps the information
  that missingness carries. Wrong when missingness is caused by the outcome, because then the
  indicator leaks the target.
- **Fill in values** (median, most frequent, or a model). Simple and often fine below about 5%.
  Wrong when values are missing for a reason, because the fill hides it and shrinks the variance.
- **Drop the column.** Right for columns that are mostly empty and unrelated to the target. Wrong
  when the few present values are the valuable ones.
- **Drop the rows.** Only when few rows are affected and they are missing at random. Wrong when
  missingness is related to the target or a group: the remaining data is then a biased sample.
- **Fix it at the source.** Best when a join or an export caused the gap.

## Stop when

You can name, for each column above 20% missing, the pattern (alone, together, by time or by group)
and a recommended option. Do not build an imputation model during the investigation.
