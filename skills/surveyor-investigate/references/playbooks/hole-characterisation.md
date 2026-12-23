# Hole characterisation

## When to use

`coverage.holes`, `coverage.pairwise` or `coverage.stratified` did not pass: a part of the area
inside the data has no rows. The evidence gives each empty region with its `center` and `ranges`.
`coverage.pairwise` gives them for each pair in `worst_pairs`, and `coverage.stratified` for each
group in `groups`.

## Questions to answer

1. Where is the largest empty region, in plain words and in the units of the data?
2. Can cases occur there in use, or is the combination impossible?
3. Is the region empty in the source, or did a filter, a join or the sampling remove the rows?
4. Does the hole exist for everyone, or only inside one group or one class?

## Steps

Start from the ranges in the report. Look at the dimension first: when `pca_used` is true, the
ranges are in component units, so work from `center` and `top_loadings`, or from
`coverage.pairwise`, which always uses original units.

```python
import pandas as pd
df = pd.read_csv(DATA)
region = {"age": (40.0, 55.0), "income": (150_000.0, 220_000.0)}   # `ranges` of one region
inside = pd.Series(True, index=df.index)
for col, (low, high) in region.items():
    inside &= df[col].between(low, high)
inside.sum(), len(df)                                # rows in the box: few or none
for col, (low, high) in region.items():              # each feature alone is well filled?
    print(col, df[col].between(low, high).mean())
```

A box around a round hole also holds rows at its corners, so a small count is normal. Then look at
the rows around the hole:

```python
near = pd.Series(True, index=df.index)
for col, (low, high) in region.items():
    margin = (high - low) / 2
    near &= df[col].between(low - margin, high + margin)
df[near & ~inside].describe()                        # what the neighbours look like
df[near].groupby(GROUP).size()                       # one group missing near the hole?
```

A scatter plot of the two features of a pair, drawn as counts in cells (`plt.hexbin`), shows the
hole without showing single rows. If the data came through a query, read its filters and joins for
a condition on these columns.

## What to report

- The one to three largest regions in original units, each with its `volume_share` from the report
  and the number of rows you counted in its box (exploratory).
- For each: impossible, possible but not collected, or removed on the way. Say what the reading
  rests on.
- For `coverage.stratified`: the groups with clearly more empty area than the data as a whole.
- The dimension and whether principal components were used, because that limits what was visible.

## Fix options

- **Leave it and record it.** Right when the combination can't occur. Note it so that nobody
  investigates it again.
- **Collect rows for the region.** Right when cases can occur there. The ranges say what to ask
  for.
- **Repair the pipeline.** Right when a filter or an inner join dropped the rows. Rerun the survey
  afterwards.
- **Limit where the model is used.** Right when the rows can't be had. Have the application refuse
  or flag cases that fall in the region.
- **Don't fill the hole with invented rows.** Interpolated or synthetic rows hide the gap from the
  next survey and teach the model nothing true.

## Stop when

The largest regions each have a reading and an option. Regions under 1% of the area are not worth a
separate look.
