# Label noise review

## When to use

`target.label_consistency` did not pass: rows that agree on every feature have different targets.
The evidence gives `conflict_rate` and the number of groups involved.

## Questions to answer

1. How many groups of identical rows disagree, and how large are they?
2. Is the disagreement noise (labelling mistakes, several annotators), or is it real: the features
   do not hold what decides the outcome?
3. Do conflicts concentrate in a period, a source, an annotator or one pair of classes?
4. For a numeric target: how far apart are the values inside a group?

## Steps

```python
import pandas as pd
df = pd.read_csv(DATA)
features = [c for c in df.columns if c not in (TARGET, ID)]   # leave out identifiers
groups = df.groupby(features, dropna=False)[TARGET]
stats = groups.agg(["size", "nunique"])
conflict = stats[stats["nunique"] > 1]
len(conflict), conflict["size"].sum(), conflict["size"].describe()
```

Which classes get confused:

```python
pairs = groups.apply(lambda s: tuple(sorted(s.astype(str).unique())))
pairs[pairs.map(len) > 1].value_counts().head(10)
```

Where conflicts concentrate:

```python
in_conflict = df.groupby(features, dropna=False)[TARGET].transform("nunique") > 1
df.assign(c=in_conflict).groupby(SOURCE_OR_PERIOD)["c"].mean().sort_values(ascending=False).head()
```

Few features make conflicts likely even with perfect labels: two customers with the same age band
and plan can behave differently. Count the features and their levels before you call it noise.

## What to report

- Number of conflicting groups and rows, and typical group size (exploratory).
- The class pairs that conflict most.
- Whether conflicts concentrate in a source, period or annotator.
- Your reading: labelling noise, or features too coarse to separate the cases.

## Fix options

- **Accept it as the noise ceiling.** When the features cannot separate the cases, no model can.
  The conflict rate bounds the accuracy that is reachable. Tell the person this number is
  exploratory.
- **Add the missing feature.** Right when the person knows what decides the outcome and it is not
  in the data.
- **Relabel the conflicting groups.** Right for labelling mistakes and when someone can judge them.
  Start with the largest groups.
- **Fix the labelling rule** when one source or annotator causes most conflicts, then relabel that
  part.
- **Aggregate the group** to one row with the majority label or the mean. Loses the information
  that the outcome varies. Wrong when the variation is real.
- **Remove conflicting rows.** Rarely right: it makes the data look cleaner than the world is, and
  test results become too optimistic.

## Stop when

You can say whether the conflicts are noise or missing information, and where they concentrate. Do
not relabel anything yourself.
