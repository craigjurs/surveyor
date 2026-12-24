# Redundancy pruning

## When to use

`info.spectrum` or `info.redundancy` did not pass: many feature columns say the same thing.
`info.spectrum` gives `effective_rank` against `p_eff` columns. `info.redundancy` gives the
`groups` of features that repeat each other, the `strongest_pairs`, and with a target the
`mrmr_ranking`.

## Questions to answer

1. Which features form each group, and why? One measurement in two units, a total and its
   parts, a code and its label, or two things that happen to move together?
2. Does the model type care? Tree models mostly don't. Linear models and distance-based
   methods do.
3. Which feature of each group should stay?
4. Does dropping the rest cost any skill?

## Steps

Look at one group from the report.

```python
import pandas as pd
df = pd.read_csv(DATA)
group = ["mean radius", "mean perimeter", "mean area"]       # one entry of `groups`
df[group].corr(method="spearman").round(2)                   # sees curved relations too
df[group].describe().T[["min", "max"]]                       # the same thing in other units?
```

For a pair with a category column, count the combinations.

```python
pd.crosstab(df["code"], df["label"]).gt(0).sum(axis=1).value_counts()   # all 1: a relabelling
```

Check what dropping costs, with the same quick model before and after.

```python
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import cross_val_score
keep = [c for c in FEATURES if c not in DROP]                # DROP: all of a group but one
for cols in (FEATURES, keep):
    print(len(cols), cross_val_score(HistGradientBoostingClassifier(), df[cols], df[TARGET],
                                     cv=5, scoring="roc_auc").mean().round(3))
```

## What to report

- Each group with the reason you found for it, and the feature you would keep (exploratory).
- The score of a quick model with all features and with one per group.
- For `info.spectrum`: effective rank against the number of columns, in one sentence.

## Fix options

- **Keep one feature per group.** Right for linear models, for distance-based methods, and when
  features cost money to collect. Wrong when the copies are noisy measurements of one thing:
  their mean is better than any one of them.
- **Combine the group.** A mean, a ratio or a difference often says more than either part, for
  example a total and one of its parts.
- **Leave it.** Right for tree models when nothing else forces a choice. Say that importance is
  split within a group.
- **Start from `mrmr_ranking`.** Right when a short feature list is wanted. It is a starting
  point, not a final selection.

## Stop when

Every group of the report has a reason and a decision. Do not hunt for weaker repeats below the
threshold.
