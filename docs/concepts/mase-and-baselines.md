# MASE and baseline forecasts

## In one sentence

A baseline is the simplest forecast anyone could make, and MASE is an error measure that says
how a forecast compares with such a simple one, so that 1 always means "no better than naive".

## Analogy

Before you hire a weather forecaster, check how often "tomorrow will be like today" is right.
That costs nothing and is right surprisingly often. A forecaster is worth paying only for what
they add to that.

## How Surveyor uses it

`ts.baseline_backtest` tries three forecasts that need no fitting:

- **naive:** the last value, repeated.
- **seasonal naive:** the value one season ago. Next Monday equals last Monday.
- **drift:** the last value plus the average change so far.

It tests each on the past (see [rolling-origin backtest](rolling-origin-backtest.md)) and
measures the error as MASE:

`MASE = mean absolute error of the forecast / mean absolute error of the one-step seasonal naive
forecast inside the training data`

The bottom of the fraction is the typical size of a one-step, one-season surprise in this
series. So MASE has no unit, and you can compare it between a series in tonnes and one in cents.

The check reports the best of the three as `best_baseline` and `best_mase`. The score is 1 at
0.8 or less and 0 at 1.5 or more. The confidence is 0.75, because a low baseline error says the
series is easy, and a high one may only say that the horizon is long.

## How to read the number

- **Below 1:** forecasting your horizon ahead with the best simple method is easier than the
  typical step-to-step surprise. The series is orderly.
- **About 1:** as hard as a one-step naive forecast.
- **Above 1.5:** even the best simple method is far off at your horizon. Either the horizon is
  long for this series, or the series has a slow cycle the baselines can't follow.
- **`best_baseline`** is worth reading by itself. `seasonal_naive` says the season carries
  the series. `drift` says the trend does. `naive` says neither helps.

## Pitfalls

- **This is the bar, not the result.** Your model's MASE on the same folds is what counts.
  If it can't beat `best_mase`, use the baseline.
- **A long horizon raises it.** MASE compares an error `h` steps ahead with a one-step error.
- **A second, longer season hurts.** Daily data with a strong yearly cycle gets a poor weekly
  seasonal naive forecast. That is a fact about the baselines, not a flaw in the data.
- **Percentage errors (MAPE) break on zeros,** which is why Surveyor does not use them.

## Further reading

- Hyndman and Koehler (2006), "Another look at measures of forecast accuracy", *International
  Journal of Forecasting*.
- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, sections 5.2
  and 5.8. https://otexts.com/fpp3/simple-methods.html
- Reference page: [baseline backtest](../checks/ts.baseline_backtest.md)
