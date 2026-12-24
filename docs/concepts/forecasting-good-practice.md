# Good practice for a forecasting project

## In one sentence

A forecast can be trusted only as far as the test behind it, so decide how you will test before
you choose a model, and keep the simplest forecast in every comparison.

## Analogy

A new recipe is judged by cooking it for guests who have not seen the kitchen. Tasting while
you cook and adjusting until you like it tells you that you like it. It doesn't tell you what
the guests will say. A forecasting model that was adjusted until its test looked good has been
tasted by the cook.

## How Surveyor uses it

Surveyor does not fit your forecasting model. It checks whether the data is ready, and its
report tells you how to go on. The steps below are the order to work in. Each one names the
part of the report that feeds it.

1. **Say what is needed.** Frequency, horizon, one series or many, one number or a range, and
   what an error costs. The report records the first three under `task`.
2. **Fix the test before any model.** Use a rolling-origin backtest: forecast from several past
   dates with only what was known then. Never split the rows at random. Choose the error measure
   now too. `ts.history` says how many test forecasts the series allows (`backtest_folds`).
   See [rolling-origin backtest](rolling-origin-backtest.md).
3. **Start with the simple forecasts.** Naive, seasonal naive and drift. `ts.baseline_backtest`
   has already scored them, and its `best_baseline` is the bar. A model that can't beat it on
   the same test is not worth its upkeep. See [MASE and baselines](mase-and-baselines.md).
4. **Pick a short list of models from what the data is like,** not from habit. The table below
   maps the report to a starting list. Take two or three of different kinds.
5. **Test all of them the same way and compare honestly.** Same dates, same horizon, same
   measure, the simple forecasts in the table. Look at the worst test period, not only the
   average.
6. **Combine.** The average of a few different models is usually as good as the best of them
   and more stable. This is one of the most repeated findings of the forecasting competitions.
7. **Give a range.** Produce an interval or quantiles, and check on the backtest that a 90%
   interval holds about 90% of the true values.
8. **Report** the chosen model, its error next to the simple forecasts, the range, and what you
   assumed.

**A starting list of models, by what the report shows.**

| The report shows | Where | Start with |
|---|---|---|
| Fewer than about 2 seasons of history, or few test forecasts | `ts.history` | Seasonal naive, exponential smoothing (ETS), Theta. Nothing with many parameters |
| A trend and one season | `ts.seasonality_trend`: both strengths high | ETS or seasonal ARIMA with automatic order selection |
| More than one season, such as day and week in hourly data | `task.frequency` below a day | MSTL, TBATS, or a model with calendar and Fourier features |
| Many related series with history and extra columns | `n_series` above 1 | One gradient-boosted tree model trained on all series, with lag, rolling and calendar features |
| Many zeros | `ts.intermittency`: class intermittent or lumpy | Croston, SBA or TSB, or a tree model with a Tweedie loss |
| The level wanders | `ts.seasonality_trend`: `suggested_differences` 1 or more | Forecast the changes. Expect wide ranges and little gain over naive |
| A recent change of level | `ts.structural_breaks` | Train on the history since the change, or mark it with a feature |
| Close to noise | `ts.forecastability` near 0 | The simple forecast with a range. Look for outside drivers before you build anything |

Neural networks and large pre-trained forecasting models come after these, and only with
enough data to justify them.

## How to read the number

- **Your model's MASE against `best_mase`.** Below it: the model adds something. Equal or
  above: use the simple forecast.
- **MASE below 1** means better than the simplest seasonal forecast was on the training data.
- **Interval coverage.** Count how often the true value fell inside your 90% interval on the
  backtest. Far below 90%: the model is too sure of itself.
- **The spread over test periods** (`mase_std` in the report). A large spread on five periods
  means the average is one draw. Do not rank two models on a difference smaller than it.

## Pitfalls

- **A feature that knows the future.** Every input for time `t` may use only what was known
  when the forecast is made. Lags shorter than the horizon, rolling averages that include the
  day itself, and averages of the target taken over the whole history are the usual culprits.
  Calendar and holiday columns are fine: they are known in advance. `ts.exogenous_leakage`
  looks for this. See [time leakage](time-leakage.md).
- **A random split.** Shuffling puts tomorrow in the training rows. The score is too good and
  means nothing.
- **Percentage errors on small numbers.** MAPE and sMAPE break on zeros and explode near zero.
  Use a scaled error such as MASE. For sporadic demand, never use a percentage error.
- **Tuning on the backtest.** A backtest is for rejecting models. If you adjust a model each
  time you see its backtest, keep one last period that no choice has touched, and test once on
  it at the end. The more versions you tried, the less the best score is worth.
- **Targets that cover a window.** If the target is "demand over the next 7 days", rows near
  the split share days with the other side. Leave a gap as long as the window. Surveyor leaves
  a gap of `horizon` between training and test rows.
- **One champion.** Picking the single best model on a short test is picking by luck. Prefer
  the average of a few.
- **Series that must add up.** Shops to regions to a total: forecast each level and reconcile
  them, or forecast the bottom and add. Surveyor checks one target and does not check this.

## Further reading

- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition.
  https://otexts.com/fpp3/
- Makridakis, Spiliotis and Assimakopoulos (2020), "The M4 Competition: 100,000 time series and
  61 forecasting methods", *International Journal of Forecasting*.
- Makridakis, Spiliotis and Assimakopoulos (2022), "M5 accuracy competition: results, findings,
  and conclusions", *International Journal of Forecasting*.
- Bergmeir and Benítez (2012), "On the use of cross-validation for time series predictor
  evaluation", *Information Sciences*.
- See also [rolling-origin backtest](rolling-origin-backtest.md), [MASE and
  baselines](mase-and-baselines.md), [intermittent demand](intermittent-demand.md) and
  [structural breaks](structural-breaks.md).
- Reference pages: [baseline backtest](../checks/ts.baseline_backtest.md),
  [history](../checks/ts.history.md)
