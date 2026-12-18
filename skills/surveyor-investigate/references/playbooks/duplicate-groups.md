# Duplicate groups

## When to use

`quality.duplicates` did not pass: the report counts exact duplicates (`n_exact`), or rows that are
equal once identifiers and time columns are ignored (`n_hidden`).

## Questions to answer

1. Are the duplicates true repeats of one event, or separate events that happen to look alike?
2. Where do they come from: a join, a double export, appended files that overlap, retries?
3. Do duplicated rows agree on the target?
4. Would a duplicate end up on both sides of a train and test split?

## Steps

```python
import pandas as pd
df = pd.read_csv(DATA)
exact = df[df.duplicated(keep=False)]
len(exact), exact.groupby(list(df.columns), dropna=False).size().describe()   # group sizes

ids_and_time = [ID, TIME]                       # the columns the profile marked as identifier or time
features = [c for c in df.columns if c not in ids_and_time]
hidden = df[df.duplicated(subset=features, keep=False)]
hidden.groupby(features, dropna=False).size().value_counts().sort_index()      # how big are the groups
```

Find the source. Duplicates that share a load date, a file or a time window point to the pipeline:

```python
hidden.groupby(pd.to_datetime(hidden[TIME]).dt.date).size().sort_values(ascending=False).head()
hidden.groupby(features, dropna=False)[ID].nunique().describe()                # same event, new ID?
```

Check the target inside the groups:

```python
hidden.groupby([c for c in features if c != TARGET], dropna=False)[TARGET].nunique().value_counts()
```

More than one target value in a group is a label conflict. `label-noise-review` covers that.

## What to report

- Counts of exact and hidden duplicate rows and groups, and the largest group (exploratory).
- Where they concentrate: dates, sources or keys.
- Whether the duplicated rows agree on the target.
- Your reading: repeated records, or real repeated events.

## Fix options

- **Remove exact repeats, keep one.** Right when a row is one event recorded twice. Wrong when
  repeats are real (two identical purchases): removing them changes the frequencies the model
  should learn.
- **Keep them, and split by group.** Put all copies of a row on the same side of every split, so a
  model is not tested on rows it has seen. Right when you cannot tell repeats from real events.
- **Fix the pipeline.** Right when a join or an overlapping export created them. The data stays
  wrong until the source is fixed.
- **Keep the latest version of each record.** Right when rows are updates of one entity. Wrong
  without a reliable time or version column.

## Stop when

You know whether the duplicates are artefacts or real events, and where they come from. Do not
search for near duplicates (rows that differ a little): that is a different question.
