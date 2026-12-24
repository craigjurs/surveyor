# Time index repair

## When to use

`ts.index_integrity` or `ts.gaps` did not pass.

- `ts.index_integrity` reports times that can't be read (`unparseable_rate`), rows that share a
  time within one series (`duplicate_timestamp_rate`), and steps that don't fit the frequency
  (`irregular_rate`). With more than 20% unreadable times or fewer than 10 readable ones it
  blocks the verdict.
- `ts.gaps` reports periods with no row or no target (`missing_period_share`), the longest run
  of them (`longest_gap_periods`) and a table of the ten longest gaps with their dates.

## Questions to answer

1. Is the frequency that Surveyor read (`frequency`, `season_length`) the one the person
   expects?
2. Are repeated times true repeats (the same record twice), several records for one period
   (which should be summed), or several series without an ID column?
3. Is a missing period "nothing happened" (a true zero), "not recorded" (unknown), or "closed"
   (no period at all, such as a weekend)?
4. Do the gaps fall at random, or on certain weekdays, months or series?

## Steps

Read the evidence first. It names the dates, so you need not search for them.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}
report["task"]["frequency"], report["task"]["season_length"]
ev["ts.index_integrity"]
ev["ts.gaps"]["gap_table"]
```

Look at the steps between times as they are.

```python
import pandas as pd
df = pd.read_csv(DATA, parse_dates=[TIME]).sort_values(TIME)
steps = df[TIME].diff().value_counts().head(8)                # one step, or several?
df[TIME].dt.dayofweek.value_counts().sort_index()             # are weekends absent?
```

For repeated times, see what differs between the rows that share one.

```python
twice = df[df.duplicated([TIME], keep=False)]                 # add the ID column for a panel
twice.groupby(TIME).nunique().max()                           # which columns differ?
```

If another column differs in every pair, it is probably a series ID that the task did not name.
Survey again with `groups` set to it.

For gaps, find where they fall.

```python
full = pd.date_range(df[TIME].min(), df[TIME].max(), freq=FREQ)
missing = full.difference(df[TIME])
pd.Series(missing.dayofweek).value_counts().sort_index()      # one weekday?
pd.Series(missing.to_period("M")).value_counts().head()       # one stretch?
```

For local hourly data, check the clock changes if `dst_suspect` is true: one hour missing in
spring and one repeated in autumn.

## What to report

- The frequency and season length, and whether the person agrees with them.
- What the repeated times are: copies, parts to add up, or separate series.
- Where the gaps fall and what a gap means in this data, from the person or marked as your
  assumption.
- Patterns you found in the gaps (exploratory).

## Fix options

- **Name the frequency or the series ID in the task.** Right when Surveyor read the wrong
  frequency or when repeated times are separate series. Nothing in the data changes.
- **Use a business-day or custom calendar.** Right when "gaps" are days on which nothing can
  happen.
- **Add up or average rows that share a time.** Sum for quantities, mean for levels. Right
  when the rows are parts of one period. Wrong for copies, which should be dropped.
- **Fill missing periods with zero.** Right only when a missing row means that nothing
  happened. This is common for sales and wrong for sensors.
- **Fill short gaps by interpolation.** Right for a few missing readings of a smooth quantity.
  It invents data, so mark the filled rows and leave them out when you measure accuracy.
- **Leave gaps and use a model that accepts them.** Right when gaps are long or their meaning
  is unknown.
- **Store times in UTC.** Right for the clock-change problem.

## Stop when

You know what a repeated time and a missing period mean in this data and have a fix for each.
Do not build the cleaned series here unless the person asks.
