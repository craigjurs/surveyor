# Deployment shift

## When to use

`coverage.reference` did not pass: the reference data, which shows where the model will be used,
differs from the training data. The evidence gives `ooc_share` (reference rows with no training row
nearby), `unseen_levels` (categories that no training row has), `adv_auc` (how well a model tells
the two apart) and `top_features`.

## Questions to answer

1. Which features differ, and in which direction?
2. Is the difference real (another season, region or customer group) or technical (another unit,
   format, or a column filled differently)?
3. How much of the reference data lies outside what the training data covers?
4. Do the features that differ matter for the prediction?

## Steps

Compare the top features one at a time.

```python
import pandas as pd
train, ref = pd.read_csv(DATA), pd.read_csv(REFERENCE)
for col in ["tenure", "plan"]:                                # `top_features` of the report
    if pd.api.types.is_numeric_dtype(train[col]):
        print(pd.concat({"train": train[col].describe(), "ref": ref[col].describe()}, axis=1))
    else:
        both = pd.concat({"train": train[col].value_counts(normalize=True),
                          "ref": ref[col].value_counts(normalize=True)}, axis=1).fillna(0)
        print(both.assign(diff=both["ref"] - both["train"]).sort_values("diff").iloc[[0, -1]])
    print(col, train[col].isna().mean(), ref[col].isna().mean())
```

A factor of 100 or 1,000 between the medians points to a unit. A category that exists on one side
only points to a renamed code. Then count the reference rows in the regions the report lists:

```python
region = {"tenure": (60.0, 96.0)}                             # `ranges` of one region
inside = pd.Series(True, index=ref.index)
for col, (low, high) in region.items():
    inside &= ref[col].between(low, high)
inside.mean(), train[list(region)].max()                      # share outside, and where training stops
```

If one column separates the two alone (a date, a batch number, an identifier), leave it out of the
features and run the survey again before you read anything else.

## What to report

- The features that differ, with the main numbers for both sides (exploratory), and for each
  whether the cause is real or technical.
- `ooc_share`, `unseen_level_share` and `adv_auc` from the report, the regions where reference
  rows have no training rows nearby, in original units, and the categories that training lacks.
- Whether the features that differ are among those the model relies on.
- Columns present on one side only (`missing_columns`, `extra_columns`).

## Fix options

- **Repair technical differences.** Units, formats, codes. Then survey again.
- **Remove a column that only marks the source**, such as a batch number.
- **Collect training rows from the new territory.** Right when `ooc_share` is high. Nothing else
  teaches the model about cases it has never seen.
- **Weight the training rows** towards the reference mix. Right when the mix changed but
  `ooc_share` is low.
- **Limit where the model is used**, or flag cases outside the covered area for a person to check.
- **Test the model on labelled reference rows** when you can get them. Only that shows whether the
  shift hurts the predictions.

## Stop when

The top features each have a cause, and you know which share of the reference data lies outside the
training data. Don't tune a model to the reference data inside this investigation.
