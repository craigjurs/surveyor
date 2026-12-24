# Stationarity, ADF and KPSS

## In one sentence

A series is stationary when it keeps returning to the same level with the same spread, and two
tests, ADF and KPSS, ask from opposite sides whether yours does.

## Analogy

A dog on a lead and a dog off the lead. The dog on the lead wanders but always comes back near
its owner. The dog off the lead goes wherever its last step took it, and where it was an hour
ago tells you little about where it will be. Many forecasting methods assume the lead.

## How Surveyor uses it

`ts.seasonality_trend` runs both tests at the 5% level:

- **ADF** (augmented Dickey-Fuller) starts from "the series wanders" and looks for evidence
  that it returns to a level.
- **KPSS** starts from "the series is stationary" and looks for evidence that it is not.

Because they start from opposite sides, the pair gives four readings:

| ADF says | KPSS says | Reading in the report |
|---|---|---|
| returns | stationary | `stationary` |
| wanders | not stationary | `difference` |
| wanders | stationary | `trend_stationary`: steady around a trend line |
| returns | not stationary | `unclear`: the tests disagree, and differencing usually settles it |

`suggested_differences` is how often the series must be differenced (each value replaced by its
change from the value before) until KPSS accepts it: 0, 1 or 2.

The check has no score. A wandering series is not bad data. It is a property that the model
must handle.

## How to read the number

- **`stationary`, 0 differences:** model the values as they are.
- **`difference`, 1:** model the changes from step to step. Prices and stock levels are usually
  like this.
- **`trend_stationary`:** take a trend line out, or let the model fit one.
- **2 differences:** rare. Check for a break or a unit change before believing it.

## Pitfalls

- **A break looks like wandering.** One jump of the level makes both tests say "difference".
  Read `ts.structural_breaks` next to this.
- **A strong season confuses both tests.** Surveyor tests the series as it is, so read the
  result together with the seasonal strength.
- **Short series give weak answers.** Below about 50 observations neither test has much to go
  on, and the pair often disagrees.
- **Stationary does not mean forecastable.** Pure noise is perfectly stationary.

## Further reading

- Dickey and Fuller (1979), "Distribution of the estimators for autoregressive time series with
  a unit root", *Journal of the American Statistical Association*.
- Kwiatkowski, Phillips, Schmidt and Shin (1992), "Testing the null hypothesis of stationarity
  against the alternative of a unit root", *Journal of Econometrics*.
- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, section 9.1.
  https://otexts.com/fpp3/stationarity.html
- Reference page: [seasonality and trend](../checks/ts.seasonality_trend.md)
