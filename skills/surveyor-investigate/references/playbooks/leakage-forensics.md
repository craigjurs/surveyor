# Leakage forensics

## When to use

`target.leakage` did not pass. The evidence field `top_features` lists each feature with its
metric and a flag:

- `leak`: the feature alone predicts the target almost perfectly. This blocks the verdict.
- `suspect`: the feature alone is very strong. It may be honest, or it may give the answer away.
- `id_signal`: an identifier or row number predicts the target, which points to the order of the
  rows or the way the data was assembled.

## Questions to answer

1. For each flagged column: **when is its value recorded, relative to the outcome?** This is the
   question that settles it. A value recorded after the outcome, or because of it, is a leak.
2. Will the column exist, with the same meaning, at the moment the model makes a prediction?
3. Is the column the target in another form (a copy, a rounded version, a sum that includes it)?
4. For `id_signal`: is the file sorted by the target, or were the classes appended one after the
   other?

## Steps

Start with what the column is, before any code. Read its name and ask the person what fills it in.
Columns such as a cancellation date, a refund amount, a closing reason or "days until event" are
typical leaks.

Then look at how the column relates to the target:

```python
import pandas as pd
df = pd.read_csv(DATA)
col = "boat"
df.groupby(df[col].isna())[TARGET].agg(["mean", "size"])      # is "filled in" itself the signal?
df.groupby(TARGET)[col].agg(["count", "nunique"])             # present for one class only?
pd.crosstab(df[col].isna(), df[TARGET], normalize="index").round(3)
```

A column that is filled in for one class and empty for the other is almost always recorded after
the outcome.

For a numeric column, check for a copy or a function of the target:

```python
df[[col, TARGET]].corr(method="spearman").iloc[0, 1]
(df[col] - df[TARGET]).describe()                             # near zero: a copy with noise
```

For `id_signal`:

```python
df[TARGET].ne(df[TARGET].shift()).sum(), len(df)              # few changes: the file is sorted by target
df[TARGET].rolling(200).mean().iloc[::200]                    # does the rate drift along the file?
```

## What to report

- For each flagged column: what it holds, when it is recorded (from the person, or marked as your
  assumption), and the pattern you found (exploratory).
- Your reading: leak, honest strong feature, or cannot tell without the data owner.
- For `id_signal`: whether the row order explains it.

## Fix options

- **Remove the column** from the features. Right when it is recorded after the outcome or will not
  be available at prediction time. This is the fix for a real leak, and the score that drops
  afterwards is the honest one.
- **Rebuild the column as of prediction time** (the balance on the day before, not at the end of
  the month). Right when an earlier version of the same information exists.
- **Confirm it as honest.** When the column is recorded before the outcome and is simply strong,
  tell Surveyor, and it stops counting as a suspect. A column at the `leak` level still blocks.

  ```
  Shell:   surveyor scan DATA --task classification --target TARGET --checked-columns "col_a,col_b" --json
  Python:  surveyor.survey(DATA, task="classification", target="TARGET", checked_columns=["col_a", "col_b"])
  ```

  Do this only on the person's word. A column confirmed by mistake is a leak the report no longer
  warns about.
- **Shuffle or re-export the rows** for `id_signal` caused by sorting, and pass real groups with
  `groups` if rows of one entity sit together.
- **Split by time** when the leak comes from future information: train on the past, test on later
  rows.

## Stop when

Every flagged column is classified as leak, honest or "needs the data owner". Do not train a model
without the column to "see how much it mattered": rescan with the package and compare the reports.
