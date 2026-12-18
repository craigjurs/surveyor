# Imbalance options

## When to use

`target.balance` did not pass: one class is rare. The evidence gives `min_class_count`,
`imbalance_ratio` and the share of each class.

## Questions to answer

1. How many rows does the rare class have? The count matters more than the percentage: 500 rare
   rows out of a million is workable, 12 out of 1,000 is not.
2. Is the rare class the one the person cares about (fraud, failure, churn)?
3. Is the rate in the data the rate the model will meet in use, or was the data filtered or
   balanced by hand?
4. Does the rate change over time or between groups?
5. What does a miss cost compared with a false alarm? The person knows this. Ask.

## Steps

```python
import pandas as pd
df = pd.read_csv(DATA)
df[TARGET].value_counts(dropna=False)
df[TARGET].value_counts(normalize=True).round(4)
```

Stability over time and across groups:

```python
rare = RARE_LABEL
(df[TARGET] == rare).groupby(pd.to_datetime(df[TIME]).dt.to_period("M")).agg(["mean", "sum"])
(df[TARGET] == rare).groupby(df[GROUP]).agg(["mean", "sum"]).sort_values("sum")
```

Count how many rare rows each fold of a five-fold split would hold: `min_class_count / 5`. Below
about 10, every evaluation number will jump around from fold to fold.

Read `target.signal` and `target.sample_sufficiency` in the same report. They say whether the rare
class can be learned at all with these features. Quote them from the digest.

## What to report

- The count and share of each class (exploratory), and the rare rows for each fold.
- Whether the rate is stable over time and across groups.
- Whether the data's rate matches the rate in use, as stated by the person.

## Fix options

- **Change nothing in the data, and choose the right metric and threshold.** Use precision and
  recall, or average precision, in place of accuracy, and set the decision threshold from the costs.
  This is the first choice in most cases.
- **Weight the classes** in the model. Cheap, no data is thrown away. Predicted probabilities then
  need recalibration.
- **Collect more rare cases.** The only fix when the rare count is too small. Targeted collection
  changes the rate, so keep track of the true rate.
- **Undersample the common class.** Speeds up training on very large data. Wrong on small data:
  it discards information.
- **Oversample or synthesise rare rows.** Can help some models. Must happen inside each training
  fold only, or the evaluation is inflated. Wrong when rare rows are few and noisy: it multiplies
  the noise.
- **Reframe the problem**: merge classes, predict over a longer window so that more cases are
  positive, or treat it as anomaly detection when positives are nearly absent.

## Stop when

You know the rare count, whether the rate is real and stable, and which option fits the costs the
person named. Do not resample the data during the investigation.
