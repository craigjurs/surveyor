# Size options

## When to use

`quality.size` did not pass: the dataset has few rows, or few rows for each usable feature
(`rows_per_feature` in the evidence).

## Questions to answer

1. Is the limit the number of rows, the number of features, or both?
2. Are more rows obtainable: more history, more sources, rows that were filtered out earlier?
3. Which features could go without much loss: nearly empty, constant, duplicated, identifiers?
4. Is the planned model simple enough for this amount of data?

## Steps

```python
import pandas as pd
df = pd.read_csv(DATA)
len(df), df.shape[1], len(df) / df.shape[1]
df.isna().mean().sort_values(ascending=False).head(10)        # nearly empty columns
df.nunique().sort_values().head(10)                           # constant or nearly constant columns
df.select_dtypes("number").corr().abs().where(lambda c: c < 1).max().sort_values(ascending=False).head(10)
```

The last line shows numeric columns that nearly repeat another one. Category columns count for more
than one feature once they are encoded: a column with 40 levels becomes up to 40 features.

```python
df.select_dtypes(exclude="number").nunique().sort_values(ascending=False).head(10)
```

Ask the person how the extract was made. A filter such as "active customers only" or "last three
months" often hides available rows.

If the task has a target, `target.learning_curve` in the same report says whether more rows of the
same kind would help. Quote its score and summary from the digest. Do not estimate that yourself.

## What to report

- Rows, columns and rows for each column (exploratory), next to the report's own figures.
- Columns that are candidates to leave out, with the reason for each.
- Where more rows could come from, as questions for the person.

## Fix options

- **Collect more rows.** The real fix when the learning curve is still rising. Costs time.
- **Use fewer features.** Remove empty, constant and repeated columns, and group rare category
  levels. Cheap, and often enough. Wrong when it removes the few informative columns: check
  relevance first.
- **Use a simpler model** with strong regularisation, and expect wider error bars.
- **Evaluate more carefully**: repeated cross-validation, no separate test split that would use up
  rows. Does not add information, but shows the uncertainty honestly.
- **Pool with related data** (another region, an earlier period). Wrong when the other data behaves
  differently from the cases the model will meet.
- **Narrow the question.** A model for the main segment only may be feasible when a model for
  everything is not.

## Stop when

You can say which of rows or features is the limit, and name one or two realistic options. Do not
start selecting features with the target: that belongs to modelling, inside cross-validation.
