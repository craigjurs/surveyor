# Density review

## When to use

`coverage.density` or `coverage.discrepancy` did not pass: the rows are spread unevenly over the
area the data spans. `coverage.density` gives the crowded regions in `regions`, each with its
`row_share`. `coverage.discrepancy` gives one number, `ratio`, and only warns.

## Questions to answer

1. Where is the crowd, and what share of the rows is in it?
2. Is it real (most customers are like that) or produced (copies, a default value, one source
   loaded several times)?
3. Does the rest of the area still have enough rows to learn from?
4. Will the model be used mostly inside the crowd, or also outside?

## Steps

Take the most crowded region from the report and count what is in it.

```python
import pandas as pd
df = pd.read_csv(DATA)
region = {"amount": (9.5, 10.5), "items": (1.0, 1.0)}        # `ranges` of the top region
inside = pd.Series(True, index=df.index)
for col, (low, high) in region.items():
    inside &= df[col].between(low, high)
inside.mean()                                                 # compare with `row_share`
for col in region:
    print(df.loc[inside, col].value_counts().head(3))         # one exact value suggests a default
df[inside].duplicated().mean(), df.duplicated().mean()        # copies inside and overall
```

Compare the crowd with the rest:

```python
df.groupby(inside)[TARGET].agg(["mean", "size"])              # does the target differ?
df.groupby(inside)[SOURCE].value_counts(normalize=True)       # one source or period behind it?
(~inside).sum()                                               # rows left outside the crowd
```

If the report also shows `quality.duplicates` or `quality.outliers`, read them first. A crowd made
of copies is a duplicates problem.

## What to report

- The crowded regions in original units, with `row_share` from the report and your own count
  (exploratory).
- Whether one exact value, one source or copies explain the crowd.
- How many rows lie outside it, and whether the target behaves differently there.
- For `coverage.discrepancy`: the ratio and one sentence that an uneven spread alone is no fault.

## Fix options

- **Leave it.** Right when the crowd is real and the model will mostly be used there. Check the
  score of the model outside the crowd separately.
- **Remove copies or repair the default.** Right when the crowd is produced. Follow the duplicates
  or missing-data findings.
- **Collect more rows outside the crowd.** Right when the thin areas matter in use.
- **Evaluate by region.** Report the model's score inside and outside the crowd, so a good overall
  number doesn't hide a weak one.
- **Thin the crowd or weight the rows.** Only when a model type suffers from it, and only on the
  training part. It changes how often the model predicts what.

## Stop when

Each crowded region with a `row_share` above 10% has a reading. Do not try to make the data even:
real data never is.
