# Type cleanup

## When to use

One of these did not pass:

- `quality.types`: columns whose values do not fit one type (numbers stored as text, mixed kinds,
  dates as text). The evidence lists `flags` for each column.
- `quality.cardinality`: category columns with very many levels, or with most rows in rare levels.
- `quality.constant`: columns with one value, or nearly so.

Also when `quality.balance`, which never fails, shows a column where one value fills most rows
and the person wants to know why: such a value is often a default or a code for "none".

## Questions to answer

1. For each flagged column: what should it be (number, date, category, identifier, free text)?
2. Why did it not parse: a currency sign, a thousands separator, a unit, mixed formats, a code for
   "unknown"?
3. For a column with many levels: is it really an identifier, free text, or a category that needs
   grouping (spelling variants, a hierarchy such as city within country)?
4. For a constant column: is it constant in the real world, or only in this extract?

## Steps

```python
import pandas as pd
df = pd.read_csv(DATA, dtype=str)                             # read as text to see the raw form
col = "price"
shape = df[col].str.replace(r"[0-9]", "9", regex=True).str.replace(r"[A-Za-z]", "a", regex=True)
shape.value_counts().head(10)                                 # the shapes of the values, not the values
pd.to_numeric(df[col].str.replace(r"[^0-9.\-]", "", regex=True), errors="coerce").isna().mean()
```

The shape table shows formats (`$9,999.99`, `99/99/9999`, `aaa`) without showing any value.

For many levels:

```python
counts = df[col].value_counts()
len(counts), (counts == 1).mean(), counts.head(10).sum() / len(df)   # levels, share seen once, share of top 10
df[col].str.strip().str.lower().nunique(), df[col].nunique()          # do case and spaces create levels?
```

For constant columns, check whether the value changes over time or across sources:

```python
df.groupby(SOURCE_OR_PERIOD)[col].nunique()
```

## What to report

- A table: column, what it is now, what it should be, and why it did not parse (exploratory).
- For columns with many levels: the number of levels, the share of rows in levels seen once, and
  whether cleaning case and spaces reduces the count.
- For constant columns: constant everywhere, or only in this extract.

## Fix options

- **Parse the column** into its real type (strip the currency sign, parse the date). Right when one
  format explains nearly every value. Record the rule so it also runs on new data.
- **Set the type and leave the values alone.** Right for codes that look like numbers (ZIP codes,
  account numbers): tell Surveyor with a schema override and tell the model they are categories.
- **Group rare levels** into "other", or use a hierarchy (city to region). Right for real categories
  with a long tail. Wrong when rare levels are the interesting ones (rare fault codes).
- **Use an encoding made for many levels** (target or hash encoding). Needs care: target encoding
  must be fitted inside each fold, or it leaks.
- **Treat it as an identifier or as text** and keep it out of the features.
- **Drop a constant column.** Right when it cannot vary. Keep it when the extract is narrower than
  the data the model will meet.

## Stop when

Every flagged column has a target type and an option. Do not rewrite the data during the
investigation: the person decides which rules to apply.
