# Frequency and seasonality

## In one sentence

The frequency is the step between two observations of a series, such as a day or a month, and
the season length is the number of steps after which its pattern repeats.

## Analogy

A shop counts its customers every day. The frequency is "daily". Saturdays are always busy, so
the pattern repeats every 7 counts: the season length is 7. December is busy too, which is a
second, longer season of 365.

## How Surveyor uses it

Every time series check needs both numbers, so Surveyor settles them first and writes them into
the report (`task.frequency`, `task.season_length`).

**Frequency.** Read from the time column of the longest series. If pandas can't name it, the
most common step is compared with the calendar steps (minute, hour, day, week, month, quarter,
year) and taken when it is within 10% of one. A time column of whole numbers is the frequency
`step`. If nothing fits, the most common step is used and the report says so.

**Season length `m`.** From the frequency:

| Frequency | First season | Also |
|---|---|---|
| minute | 60 | 1,440 |
| hour | 24 | 168 |
| day | 7 | 365 |
| business day | 5 | |
| week | 52 | |
| month | 12 | |
| quarter | 4 | |
| year | 1 (none) | |

For a frequency such as "every 15 minutes" the table is scaled: 96 steps make a day. For `step`
the season is read from the series: the lag at which the series looks most like itself, if that
likeness is beyond what noise gives.

You can set both yourself: `frequency` in the task, and `[timeseries] season_length` in the
configuration.

## How to read the number

- **`D`, season of 7:** daily data, and the checks look for a weekly pattern.
- **`MS`:** monthly, stamped at the start of the month. `ME` is the end of the month.
- **`season_length = 1`:** no season is assumed. Seasonal checks and the seasonal naive forecast
  are left out.
- **`season_length_from`** in `ts.index_integrity` says where the number came from: the
  frequency, the task, the configuration, or the series itself.

## Pitfalls

- **The table gives the usual season, not yours.** Daily data from a factory that runs five
  days has a season of 5. Hourly data on a yearly cycle needs 8,760. Set it.
- **Only the first season is used for scoring.** The "also" seasons are described by
  `ts.seasonality_trend`.
- **Daylight saving time** makes local hourly data skip or repeat an hour twice a year.
  `ts.index_integrity` flags this as `dst_suspect`. Store times in UTC.
- **Mixed frequencies in one table** (some series daily, some weekly) are read with the
  frequency of the longest series.

## Further reading

- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, chapter 2,
  "Time series graphics". Free at https://otexts.com/fpp3/
- Reference page: [index integrity](../checks/ts.index_integrity.md)
