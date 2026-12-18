# Signal diagnosis

## When to use

One of these did not pass:

- `target.signal`: a quick model predicts the target little better than a baseline.
- `target.validity`: the target has missing values, a class is too small, or the target does not
  fit the task.
- `target.distribution` (regression): the target is heavily skewed, has spikes, or has few distinct
  values.

## Questions to answer

1. Is the target itself sound: present, correctly typed, with the classes or range the person
   expects?
2. Is the weak signal real (the features do not explain the outcome), or caused by the setup: wrong
   target column, identifiers used as features, a time order that the random split ignores?
3. Which features carry what signal there is?
4. Does the person know of a driver of the outcome that is not in the data?

## Steps

Check the target first.

```python
import pandas as pd
df = pd.read_csv(DATA)
y = df[TARGET]
y.isna().mean(), y.nunique(), y.dtype
y.value_counts(dropna=False).head(10)                          # classification
y.describe(percentiles=[.01, .25, .5, .75, .99])               # regression
(y == y.mode()[0]).mean()                                      # a spike at one value, such as 0
```

Rows without a target cannot train a supervised model. A spike at zero in a numeric target often
means two questions in one column: "does it happen" and "how much".

Then look at single features, cheaply:

```python
num = df.select_dtypes("number").drop(columns=[TARGET], errors="ignore")
num.corrwith(pd.to_numeric(y, errors="coerce"), method="spearman").abs().sort_values(ascending=False).head(10)
col = "plan"                                                   # one category column at a time
df.groupby(col)[TARGET].agg(["mean", "size"]).sort_values("size", ascending=False).head(10)
```

The report already holds the per-feature strength that `target.leakage` measured, in its evidence
field `top_features`. Read that list before computing your own: it is cross-validated.

Check whether time matters:

```python
df.sort_values(TIME).assign(block=lambda d: pd.qcut(range(len(d)), 5, labels=False)).groupby("block")[TARGET].mean()
```

A target rate that drifts across blocks means a random split mixes past and future.

## What to report

- The state of the target: missing share, classes or range, spikes (exploratory).
- The few features with the strongest single relation to the target (exploratory), next to the
  report's `top_features`.
- Whether the outcome drifts over time.
- What the person says is missing from the data.

## Fix options

- **Fix the target.** Remove rows without a target for training, merge classes that are too small,
  or split a spiked numeric target into "whether" and "how much". Right when the target is the
  problem.
- **Transform a skewed numeric target** (logarithm) for models that assume symmetric errors. Tree
  models rarely need it. Remember to transform predictions back.
- **Add features** that the person names as drivers. This is the real fix for weak signal.
- **Build features from what exists**: ratios, time since an event, counts per customer. Useful
  when raw columns hold the information in a form models cannot use.
- **Accept a modest model** when a small lift is still worth money. Say what "better than
  guessing" means for the decision.
- **Stop the project.** A legitimate result. Weak signal found now is cheaper than weak signal
  found after three months of modelling.

## Stop when

You know whether the target is sound and whether the weakness is real or caused by the setup. Do
not tune models to squeeze out signal: that is modelling, and its result would not be comparable
with the report.
