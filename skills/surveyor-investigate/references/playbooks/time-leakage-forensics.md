# Time leakage forensics

## When to use

`ts.exogenous_leakage` did not pass. The evidence field `columns` lists each tested column with
`same_time_r2` (how well it alone tells the target of the same row), `peak_lag` and `peak_correlation`
(the shift at which its changes match the changes of the target best) and a flag:

- `leak`: it tells the target of the same moment almost exactly. This blocks the verdict.
- `ahead_of_target`: its changes show what the target does later.
- `tracks_level`: it follows the level of the target closely, though not its changes.
- `lag_of_target`: it repeats the target with a delay. This is allowed.

`n_not_declared_known` counts the columns that a model would need at forecast time and that
nobody has declared as known in advance.

## Questions to answer

1. For each flagged column: **at the moment you make the forecast, will you have its value for
   the period you forecast?** This settles it.
2. When is the value written, and is it changed later?
3. Is the column the target in another form: a total that includes it, a rounded copy, a
   conversion?
4. Is a column flagged `ahead_of_target` a true early signal, or stamped with the wrong time?

## Steps

Start with what the column is, before any code. Ask the person which system fills it and when.
Columns such as shipped quantity, invoiced amount, closing stock or an "actual" next to a
"planned" are typical leaks.

Read the evidence.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}["ts.exogenous_leakage"]
[(c["feature"], c["flag"], round(c["same_time_r2"], 3), c["peak_lag"]) for c in ev["columns"]]
```

For a `leak`, look for a copy or a function of the target.

```python
import pandas as pd
df = pd.read_csv(DATA, parse_dates=[TIME]).sort_values(TIME)
col = "shipped"
(df[col] / df[TARGET]).describe()                             # a constant ratio: a conversion
(df[col] - df[TARGET]).describe()                             # near zero: a copy with noise
```

For `ahead_of_target`, see the lead yourself.

```python
changes = df[[col, TARGET]].diff()
for k in range(-3, 4):
    print(k, round(changes[col].corr(changes[TARGET].shift(-k)), 2))   # k > 0: the column moves first
```

A match at a positive `k` that equals a processing delay the person recognises (invoices
written three days after orders, both stored under the order date) is a time stamp problem.

If the table keeps both an event time and a load time, compare them.

```python
(df[LOADED_AT] - df[TIME]).describe()                         # how long after the period is it known?
```

Ask of every remaining column whether it is known in advance. Those that are, name in the
configuration, and they stop counting:

```toml
[timeseries]
known_future = ["holiday", "planned_price"]
```

## What to report

- For each flagged column: what it holds, when it is written (from the person, or marked as
  your assumption), and what you found (exploratory).
- Your reading for each: leak, true early signal, known in advance, or can't tell without the
  data owner.
- The columns to remove, to lag, and to declare as known.

## Fix options

- **Remove the column.** Right for a copy or a result of the target.
- **Use its past values only.** Shift it by at least the horizon. Right when the column is
  honest and simply not known yet for the period you forecast.
- **Declare it in `known_future`.** Right for calendars, plans and prices set in advance. Only
  when the planned value is what the table holds, not the value as it turned out.
- **Rebuild the table "as known then".** Right when values are revised after the fact. Each row
  should hold what was known at its time.
- **Forecast the column too.** Right for a real driver that is not known in advance, such as
  weather. Its forecast error then becomes part of yours.
- **Keep a true early signal.** Right when the lead is real and the person can explain it.
  It is the most valuable kind of column there is.

## Stop when

Every flagged column has a reading and an action, and the person has confirmed when each one is
known. Then survey again without the leaks.
