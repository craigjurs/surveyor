# Rolling-origin backtest

## In one sentence

A backtest pretends to stand at a past date, forecasts from there with only what was known
then, and compares the forecast with what really happened; doing it from several dates is the
rolling origin.

## Analogy

To test a weather forecaster fairly, give them the records up to 1 March and ask for the first
week of March. Then the records up to 8 March and ask for the next week. You never hand them
next week's weather with the question. Shuffling the days and hiding a random fifth would do
exactly that.

## How Surveyor uses it

**For a series.** `ts.baseline_backtest` takes the last 5 origins (`[timeseries]
backtest_folds`), one horizon apart. At each it uses everything before the origin as history
and forecasts `horizon` steps. `ts.history` counts how many such folds the series allows:

`folds = (observations − shortest history) // horizon`, where the shortest history is the
largest of 2 seasons, 3 horizons and 30 observations.

**For a table with a time column.** When you set `time` in a classification or regression task,
the checks that fit models (`target.signal`, `target.leakage`, `target.learning_curve`,
`info.target_information`) stop using shuffled folds. They use folds in time order: each model
learns from earlier rows and is tested on later rows, with a gap of `horizon` distinct times
between the two when a horizon is set. The evidence then holds `cv_scheme: forward_chaining`.
The earliest rows are never tested, so `n_held_out` is smaller than the row count.

`ts.exogenous_leakage` scores single columns in the same way.

## How to read the number

- **`backtest_folds: 5` or more:** enough history to test a model several times.
- **`backtest_folds: 1` or 0:** one test, or none. Any accuracy number from this series is one
  draw, not an estimate.
- **`history_to_horizon`:** how many horizons fit into the history. Below 3 there is nothing to
  learn from. From 10 on the check is satisfied.
- **A lower signal score with a time column than without** is the honest one. The gap between
  the two is how much the shuffled folds were flattering the data.

## Pitfalls

- **Shuffled folds on time-ordered data are too kind.** Neighbouring rows are alike, so a model
  tested on a row between two training rows looks better than it will be on next month.
- **Each fold is one period.** If the last year was unusual, all five folds may sit in it.
- **A backtest is for rejecting models, not for tuning them.** Adjust a model until the backtest
  looks good, and the backtest no longer tells you anything.
- **Without a gap, a forecast for 14 days ahead can lean on yesterday.** Set `horizon` so that
  the gap is real.

## Further reading

- Tashman (2000), "Out-of-sample tests of forecasting accuracy: an analysis and review",
  *International Journal of Forecasting*.
- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, section 5.10.
  https://otexts.com/fpp3/tscv.html
- See also [cross-validation](cross-validation.md).
- Reference pages: [history](../checks/ts.history.md), [baseline
  backtest](../checks/ts.baseline_backtest.md)
