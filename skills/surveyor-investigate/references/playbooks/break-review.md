# Break review

## When to use

`ts.structural_breaks` did not pass: the series changed its level, and the stretch since the
last change is short. The evidence holds `n_breaks`, `break_dates`, `last_regime_share` (the
share of the history since the last break) and `last_regime_seasons` (the same in seasons). For
many series it holds `series_with_breaks`.

## Questions to answer

1. What happened on each break date? This is the question that settles it, and only the person
   can answer it.
2. Is the break in the world (a new price, a new competitor) or in the record (a new system, a
   unit change, a new definition)?
3. Is it a jump to a new level, or the start of a different trend?
4. Is the stretch since the last break long enough to learn from?
5. For many series: do they break on the same date?

## Steps

Read the dates.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}["ts.structural_breaks"]
ev["break_dates"], ev["last_regime_share"], ev["last_regime_seasons"]
```

Compare the level before and after each date.

```python
import pandas as pd
df = pd.read_csv(DATA, parse_dates=[TIME]).sort_values(TIME)
y = df.set_index(TIME)[TARGET]
cuts = [y.index.min(), *pd.to_datetime(ev["break_dates"]), y.index.max()]
for a, b in zip(cuts, cuts[1:]):
    part = y[a:b]
    print(a.date(), b.date(), len(part), round(part.mean(), 2), round(part.std(), 2))
```

A ratio between two levels that is a round number (10, 100, 1,000, 2.54) points to a unit
change. A break on the first day of a year or month points to a system or a definition.

See whether other columns break on the same date.

```python
when = pd.to_datetime(ev["break_dates"][-1])
num = df.set_index(TIME).select_dtypes("number")
(num[when:].mean() / num[:when].mean()).sort_values()         # which columns moved with it?
```

Check whether it is a jump or a new slope.

```python
after = y[when:]
after.diff().mean(), y[:when].diff().mean()                   # change per step, after and before
```

## What to report

- Each break date with the level before and after.
- What happened on that date, from the person. If nobody knows, say so.
- Your reading: change in the world, change in the record, or unknown.
- How much history the last regime holds, in seasons.
- Other columns that moved on the same date (exploratory).

## Fix options

- **Correct the record.** Right for unit changes and definition changes: convert the old
  stretch to the new unit. The break then disappears, and the whole history counts again.
- **Train on the last regime only.** Right when the world changed and the old level won't come
  back. It costs history, so check `ts.history` on the shortened series.
- **Keep everything and add a column for the regime** (0 before, 1 after). Right when the
  season and the reactions to other columns stayed the same and only the level moved.
- **Model changes instead of levels.** Right when breaks are frequent and small, which is a
  wandering series more than a broken one.
- **Wait.** Right when the break is recent and the decision can wait for a season of new data.
- **Leave it.** Right when the "break" is one known event that is over, such as a strike.
  Mark the period instead.

## Stop when

Each break has an explanation or is marked as unexplained, and you can say which stretch of
history a model should learn from. Do not fit a forecasting model here.
