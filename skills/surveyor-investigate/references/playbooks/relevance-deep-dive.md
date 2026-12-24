# Relevance deep dive

## When to use

`info.relevance` or `info.target_information` did not pass: single features say little about
the target, or a quick model removes little of the uncertainty about it. `info.relevance` gives
`top_features` with `mi_nats`, `information_coefficient`, `mi_interval_90` and `relevant`.
`info.target_information` gives `fraction_explained`.

## Questions to answer

1. Do any features pass the shuffle test (`relevant: true`), and how strong are they?
2. Is the signal in combinations of features that one-at-a-time measures miss?
3. Is a strong feature suspiciously strong? That is a leakage question.
4. What is missing: features closer to the cause, more rows, or a cleaner target?

## Steps

Compare the two views of signal in the report: one feature at a time (`info.relevance`) and all
together (`target.signal`, `info.target_information`).

```python
import json
report = json.load(open(REPORT))
by_id = {r["check_id"]: r for r in report["results"]}
top = by_id["info.relevance"]["evidence"]["top_features"]
[(f["feature"], round(f["information_coefficient"], 2), f["relevant"]) for f in top[:10]]
by_id["info.target_information"]["evidence"]["fraction_explained"]
```

- **Low alone, high together:** the signal is in combinations. Look for the pairs.
- **Low in both:** the features don't hold it.
- **One feature far above the rest:** read `target.leakage` before you trust it.

Look at the shape of the strongest relations.

```python
import pandas as pd
df = pd.read_csv(DATA)
feature = top[0]["feature"]
df.groupby(pd.qcut(df[feature], 10, duplicates="drop"), observed=True)[TARGET].agg(["mean", "size"])
```

Test for a combination with a small model on two features.

```python
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import cross_val_score
for cols in (["a"], ["b"], ["a", "b"]):
    print(cols, cross_val_score(HistGradientBoostingClassifier(), df[cols], df[TARGET],
                                cv=5, scoring="roc_auc").mean().round(3))
```

## What to report

- The relevant features with their information coefficient and interval (from the report).
- Whether the features do better together than alone, with the numbers of both views.
- The shape of the two or three strongest relations, as a table of deciles (exploratory).
- What kind of feature seems to be missing, in the words of the domain.

## Fix options

- **Build features closer to the cause.** Ratios, differences, counts over a time window, or
  data from another source. This is the usual way to more signal.
- **Clean the target.** If `target.label_consistency` did not pass, noise in the target caps
  every measure here.
- **Collect more rows.** Only when `target.learning_curve` still rises. More rows don't add
  information that the features lack.
- **Accept a modest model.** Right when the outcome is partly chance. Say what the model can
  and can't do.

## Stop when

You can say in two sentences where the signal is and what is missing. Do not tune models here.
