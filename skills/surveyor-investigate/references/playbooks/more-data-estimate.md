# More data estimate

## When to use

One of these did not pass:

- `target.learning_curve`: the quick model is still improving as it sees more rows, so the dataset
  is probably too small for what the features can give.
- `target.sample_sufficiency`: too few rows for each encoded feature (classification: rows of the
  smallest class for each feature, `epv` in the evidence).

## Questions to answer

1. Is the limit the number of rows, the number of rare-class rows, or the number of encoded
   features?
2. Which columns blow up the feature count once they are encoded?
3. Roughly how many more rows would be needed, and can the person get them?
4. Would fewer features bring the ratio into a comfortable range without losing much?

## Steps

Read the two checks in the report first. `target.learning_curve` gives the curve (`points`) and its
final slope (`tail_slope`). `target.sample_sufficiency` gives `n_encoded_features`,
`min_class_count` and `epv`. These are Surveyor results: quote them from the digest.

Find what drives the feature count:

```python
import pandas as pd
df = pd.read_csv(DATA)
levels = df.drop(columns=[TARGET]).select_dtypes(exclude="number").nunique().sort_values(ascending=False)
levels.head(10), levels.sum(), df.select_dtypes("number").shape[1]
```

A few category columns with many levels usually account for most encoded features. `type-cleanup`
covers what to do with them.

A rough target for rows (exploratory): with `k` encoded features and a comfortable ratio of 20,
classification needs about `20 * k` rows in the smallest class. Compare that with the count you
have, and with what grouping rare levels would do to `k`:

```python
k_now = N_ENCODED_FEATURES                                     # from the report
rare_grouped = sum(min(n, 10) for n in levels)                 # if each column kept its top 10 levels
20 * k_now, 20 * (rare_grouped + df.select_dtypes("number").shape[1])
```

Do not extend the learning curve by eye to a promised score. Say only what it shows: still rising,
or levelled off.

## What to report

- The report's own figures for both checks, quoted from the digest.
- The columns that add the most encoded features (exploratory).
- A rough range for the rows needed at the current feature count, and after grouping rare levels
  (exploratory, and labelled as a rule of thumb).
- Whether more rows are obtainable, as answered by the person.

## Fix options

- **Collect more rows**, of the rare class first when the task is classification. The right fix
  when the curve is still rising. Say that the gain per extra row shrinks as the curve flattens.
- **Reduce the encoded features**: group rare levels, drop identifiers and free text from the
  features, remove near copies. Often the fastest way to a healthy ratio.
- **Use a simpler or more regularised model.** Works with fewer rows for each feature, at the cost
  of some accuracy.
- **Go ahead and report wide error bars.** Acceptable for a first version when decisions are low
  stakes. Use repeated cross-validation so the uncertainty is visible.
- **Change nothing** when the curve has levelled off: more rows of the same kind will not help, and
  the lever is better features (see `signal-diagnosis`).

## Stop when

You can name the limit (rows, rare rows or features) and give a rough, labelled range for what
would be enough. Do not fit your own learning curves: rescan after a change and compare the reports.
