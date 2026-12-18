# Outlier review

## When to use

`quality.outliers` did not pass: some continuous columns have many values beyond the fences. The
evidence field `columns` gives the rate, the method and the fences for each column.

## Questions to answer

1. Which columns have the outliers, and on which side (low or high)?
2. Are they errors (wrong unit, placeholder such as 999999, a typing slip), or real extreme cases?
3. Do they belong to one group (a product line, a country) that simply has a different scale?
4. Are they related to the target? Extreme cases are sometimes exactly what the model must catch.

## Steps

Use the fences from the report so you look at the same values the check flagged.

```python
import pandas as pd
df = pd.read_csv(DATA)
col, low, high = "amount", LOWER_FENCE, UPPER_FENCE          # from the evidence of the check
out = df[(df[col] < low) | (df[col] > high)]
len(out), (df[col] < low).sum(), (df[col] > high).sum()
df[col].describe(percentiles=[.01, .05, .5, .95, .99])
out[col].value_counts().head(5)                               # one repeated value suggests a placeholder
```

Look for a cause:

```python
(out[col] / df[col].median()).round().value_counts().head()   # factors of 100 or 1000: a unit problem
out.groupby(GROUP).size().sort_values(ascending=False).head() # one group with another scale?
df.assign(is_out=df.index.isin(out.index)).groupby("is_out")[TARGET].mean()
```

A histogram on a log axis shows quickly whether the tail is one smooth shape or a separate clump.

## What to report

- For each flagged column: the number of low and high outliers and the main percentiles
  (exploratory).
- Repeated values that look like placeholders, named as values of a column only when they are
  codes such as 999999, never personal data.
- Whether the outliers sit in one group, and whether they relate to the target.
- Your reading for each column: error, placeholder, other scale, or real extremes.

## Fix options

- **Leave them.** Right when they are real and the model must handle such cases. Tree models are
  not disturbed by extreme feature values.
- **Turn placeholders into missing values.** Right for codes such as -1 or 999999. Then the missing
  data rules apply.
- **Correct the unit.** Right when a known factor explains them. Needs confirmation from whoever
  owns the data.
- **Transform the column** (logarithm) or **cap it** at a percentile. Helps linear models and
  distance-based methods. Wrong when the extreme values carry the signal.
- **Remove the rows.** Only for proven errors. Wrong for real cases: the model will meet them in
  use and will never have seen one.
- **Model the group separately**, or add the group as a feature, when one group has another scale.

## Stop when

Each flagged column has a reading and an option. Do not hunt for outliers in columns the check did
not flag.
