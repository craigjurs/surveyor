# Series outlier review

## When to use

`ts.outliers` did not pass, or it passed and names dates that the person wants explained. The
evidence holds `n_outliers`, `outlier_share`, `n_above`, `n_below`, `recent_outliers` (those in
the most recent `recent_window` steps) and `largest_outlier_dates`. For many series it holds
`series_with_outliers`.

## Questions to answer

1. What happened on each date? Only the person can answer this, and it settles the rest.
2. Is each value an event in the world (a promotion, a holiday, a stock-out) or a fault in the
   record (a typing error, a double load, a missing value written as 0)?
3. Do the unusual values come back on a calendar pattern, such as the same week every year?
4. Do they go one way only, up or down?
5. How much do they move the simple forecasts and their error?

## Steps

Read the dates.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}["ts.outliers"]
ev["n_outliers"], ev["n_above"], ev["n_below"], ev["largest_outlier_dates"]
```

Look at each one next to its neighbours.

```python
import pandas as pd
df = pd.read_csv(DATA, parse_dates=[TIME]).sort_values(TIME)
y = df.set_index(TIME)[TARGET]
for day in pd.to_datetime(ev["largest_outlier_dates"]):
    at = y.index.get_indexer([day], method="nearest")[0]
    near = y.iloc[max(at - 3, 0) : at + 4]
    print(day.date(), round(float(y.iloc[at]), 2), "typical nearby:", round(float(near.median()), 2))
```

A value of exactly 0, or exactly twice or ten times its neighbours, points to the record. A
value that other columns move with points to an event.

See whether they follow the calendar.

```python
days = pd.to_datetime(ev["largest_outlier_dates"])
pd.DataFrame({"weekday": days.day_name(), "month": days.month, "day": days.day})
```

Measure what they do to the simple forecast.

```python
capped = y.clip(y.quantile(0.01), y.quantile(0.99))
for name, s in {"as it is": y, "capped": capped}.items():
    naive_error = (s - s.shift(SEASON)).abs().mean()
    print(name, round(float(naive_error), 3))
```

## What to report

- Each of the largest unusual values with its date, its size and the typical value near it.
- What happened on that date, from the person. If nobody knows, say so.
- Your reading for each: event, fault in the record, or unknown.
- Whether they follow the calendar (exploratory).
- How much the error of the seasonal naive forecast changes when they are capped.

## Fix options

- **Correct the record.** Right for faults: a typing error, a double load, a 0 that means
  "missing". Replace with the true value, or mark as missing and let `ts.gaps` count it.
- **Keep it and add a column for the event** (1 on promotion days, holidays, strikes). Right
  when the event is real and will come again. The model then learns its size.
- **Cap the values for training** (winsorise) and keep them for testing. Right when the cause
  is unknown and you don't want a few points to steer the model.
- **Use a loss that large errors pull less**, such as Huber or a quantile loss. Right when the
  series is jumpy by nature.
- **Leave them.** Right when the peaks are what you need to forecast, as with demand surges.
  Then judge the model on those periods on purpose.

## Stop when

Each of the largest unusual values has an explanation or is marked as unexplained, and you can
say for each kind whether to correct, mark, cap or keep it. Do not fit a forecasting model here.
