# Structure check

## When to use

`info.noise_floor` reports little shared structure: `k_signal` is 0 or 1, or `signal_share` is
small. For clustering and representation the check is scored and can fail. For other tasks it
only informs, and this playbook is for someone who wants to know why.

## Questions to answer

1. Do the columns share nothing, or is the structure of a kind this check can't see (curved, or
   in a few rows only)?
2. Is the structure hidden by scale, by heavy tails or by one dominant column?
3. Which columns move together, if any?
4. Is grouping or compressing this data a sound plan?

## Steps

Read the numbers of the report.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r for r in report["results"]}["info.noise_floor"]["evidence"]
ev["k_signal"], ev["signal_share"], ev["k_marchenko_pastur"]
list(zip(ev["eigenvalues"][:5], ev["permutation_thresholds"][:5]))   # how close was it?
```

Look for relations that are not straight lines.

```python
import pandas as pd
df = pd.read_csv(DATA)
num = df.select_dtypes("number")
pearson, spearman = num.corr().abs(), num.corr(method="spearman").abs()
(spearman - pearson).stack().nlargest(5)                      # curved or heavy-tailed pairs
```

Look at heavy tails, which can hide structure from a method built on variance.

```python
num.skew().abs().nlargest(5)
import numpy as np
logged = num.apply(lambda s: np.log1p(s - s.min()) if abs(s.skew()) > 2 else s)
logged.corr().abs().where(lambda c: c < 1).max().nlargest(5)  # do relations appear?
```

If the report has `info.redundancy`, its `strongest_pairs` use a measure that sees relations of
any shape. Compare.

## What to report

- `k_signal` and `signal_share`, with how far the first eigenvalues are from their thresholds.
- Pairs of columns that are related in a curved way, or only after a log (exploratory).
- A plain statement: do the columns share structure that grouping or compressing could use?

## Fix options

- **Transform heavy-tailed columns** (log, rank) and survey again. Right when relations appear
  after the transform.
- **Add columns that describe the same things from other sides.** Structure needs columns that
  have something in common.
- **Drop the plan to cluster or compress.** Right when the columns really are independent. Each
  one can still be useful alone.
- **Use a method for curved structure.** Only when you found such relations. This check and PCA
  will not confirm it.

## Stop when

You can say whether the columns share structure, and of what kind. Do not run clustering here.
