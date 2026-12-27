# Cluster validity

## When to use

`cluster.tendency`, `cluster.structure` or `cluster.stability` did not pass.

- `cluster.tendency`: the rows don't bunch (`hopkins` near 0.5).
- `cluster.structure`: the groups are not well separated (`best_silhouette`), or the gap
  statistic found one group (`k_gap` of 1). It gives three counts of groups (`k_gap`,
  `k_silhouette`, `k_bic`) and a table for each count (`per_k`).
- `cluster.stability`: different parts of the data give different groups (`mean_ari`).

## Questions to answer

1. Does the data have groups, or a continuous spread that any method will cut somewhere?
2. If the three counts differ, why? Groups inside groups, long groups, or none?
3. Is one column, or a few, deciding the groups? Is that the column the person cares about?
4. Would the groups be useful even if they are not "real", as a way to cut a spread into
   manageable parts?

## Steps

Read the three checks together.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}
ev["cluster.tendency"]["hopkins"]
s = ev["cluster.structure"]
s["k_gap"], s["k_silhouette"], s["k_bic"], s["best_silhouette"]
[(row["k"], row["silhouette"], round(row["gap"], 3)) for row in s["per_k"]]
ev["cluster.stability"]["k"], ev["cluster.stability"]["mean_ari"]
```

Read them like this:

- Hopkins near 0.5 and `k_gap` of 1: no groups. Stop looking for them.
- Hopkins high, `k_gap` of 1: uneven, and not in separate groups. Often one dense core with a
  halo, or a few far-out rows.
- The counts differ, with the smallest from the gap: groups inside groups. Both counts are
  right, at different levels.
- Silhouette low, stability high: the cut is repeatable and the groups touch. It is a
  segmentation of a spread.

Look at the data in two directions.

```python
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler
df = pd.read_csv(DATA)
num = df.select_dtypes("number").dropna()
xy = PCA(2).fit_transform(StandardScaler().fit_transform(num))
pd.DataFrame(xy).plot.scatter(0, 1, s=4, alpha=0.4)
```

Find which columns separate the groups.

```python
from sklearn.cluster import KMeans
k = s["k_silhouette"]
labels = KMeans(k, n_init=10, random_state=0).fit_predict(StandardScaler().fit_transform(num))
means = num.groupby(labels).mean()
((means.max() - means.min()) / num.std()).sort_values(ascending=False).head(8)
pd.Series(labels).value_counts()                              # one tiny group: far-out rows
```

If one column leads by far, the "groups" may be that column alone. Check whether it should be
in the table at all (an ID, a year, a size measure that dwarfs the rest).

Check heavy tails, which create far-out groups of a few rows.

```python
num.skew().abs().sort_values(ascending=False).head(5)
```

## What to report

- Hopkins, the three counts, the best silhouette and the stability.
- Your reading: separate groups, groups inside groups, a spread that can be segmented, or no
  structure.
- The columns that separate the groups, and group sizes (exploratory).
- Whether one column or a few far-out rows drive the result (exploratory).

## Fix options

- **Choose the columns on purpose.** Keep those that describe what the groups should be about,
  and drop IDs, dates and size measures. Right in most cases, and the most effective fix.
- **Transform heavy-tailed columns** (log, rank) and survey again. Right when a few extreme
  rows form their own group.
- **Use the groups as a segmentation and say so.** Right when the cut is stable and useful, and
  the data is a spread. Don't describe the segments as natural types.
- **Use a method for the shape you saw.** Density-based methods for long or bent groups,
  mixture models for groups of different sizes. Right only when the picture shows such shapes.
- **Report both levels** when there are groups inside groups.
- **Drop the plan to cluster.** Right when Hopkins is near 0.5 and the gap statistic finds one
  group. Describe the spread instead.

## Stop when

You can say which of the four readings applies and which columns drive it. Do not deliver a
final clustering here.
