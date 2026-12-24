# STL decomposition

## In one sentence

STL splits a series into three parts that add up to it again: a slow trend, a pattern that
repeats every season, and what is left over.

## Analogy

A recording of a choir on a ship. There is the slow roll of the ship, the song that repeats
verse after verse, and the coughs and creaks. Separate the three tracks and you can say how
much of the sound is song and how much is noise.

## How Surveyor uses it

`ts.seasonality_trend` runs STL with the season length `m` (see [frequency and
seasonality](frequency-and-seasonality.md)) and a robust fit, so that single odd values don't
bend the trend. From the three parts it computes two strengths between 0 and 1:

- **seasonal strength** `= max(0, 1 − Var(remainder) / Var(seasonal + remainder))`
- **trend strength** `= max(0, 1 − Var(remainder) / Var(trend + remainder))`

Both ask the same thing: once this part is put back, how much of the movement does it explain?

The check has no score. It describes the series, and it advises a seasonal model when the
seasonal strength is above 0.6 and a trend term when the trend strength is above 0.6.

`ts.structural_breaks` also uses STL, to take the season out before it looks for jumps. When
statsmodels is not installed it uses the classical method instead: a moving average for the
trend and the mean of each place in the season.

## How to read the number

- **Seasonal strength above 0.6:** the season carries the series. A model without a seasonal
  part will be wrong in the same way every season.
- **Seasonal strength below 0.3:** little repeats at this season length.
- **Trend strength above 0.6:** the level rises or falls over the long run.
- **Both low:** the series is mostly remainder. Look at `ts.forecastability`.

## Pitfalls

- **STL finds a season if you ask for one.** Give it noise and `m = 7` and it returns a small
  weekly pattern. Read the strength, not the picture.
- **The parts add up.** A series whose season grows with its level (sales that double, with
  swings that double too) fits better after taking logs.
- **It needs two full seasons** at least, and more for a steady answer.
- **One season length at a time.** Daily data with a weekly and a yearly pattern is described
  for each length in turn.

## Further reading

- Cleveland, Cleveland, McRae and Terpenning (1990), "STL: a seasonal-trend decomposition
  procedure based on loess", *Journal of Official Statistics*.
- Wang, Smith and Hyndman (2006), "Characteristic-based clustering for time series data", *Data
  Mining and Knowledge Discovery* (the two strengths).
- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, section 3.6.
  https://otexts.com/fpp3/stl.html
- Reference page: [seasonality and trend](../checks/ts.seasonality_trend.md)
