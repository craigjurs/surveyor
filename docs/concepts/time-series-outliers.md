# Unusual values in a time series

## In one sentence

An unusual value (an outlier) in a time series is one that stands far apart from its
neighbours in time, after the season and the level of the series are accounted for.

## Analogy

A bathroom scale that shows your weight within half a kilo every morning, and one morning shows
20 kilos more. You don't conclude that you gained 20 kilos overnight. You ask whether you were
holding the cat, or whether the scale stood on the carpet. Either way you would not want that
reading in the average.

## How Surveyor uses it

`ts.outliers` looks at each series in four steps.

1. It takes the season out (see [STL](stl-decomposition.md)), so that a busy Saturday is not
   called unusual for being a Saturday.
2. It follows the level of the series with a running median over one season, at least 7 steps.
   A median is the middle value of its window, so one spike can't pull it.
3. It measures the usual noise of the series from its changes from one step to the next, with
   a measure that a few spikes hardly disturb (the median absolute deviation).
4. A value further from the level than 4.7 times that noise counts as unusual. The 4.7 is the
   rule of 3 interquartile ranges beyond the quartiles that Hyndman's `tsoutliers` uses,
   written as standard deviations.

It reports how many values are unusual, their share, how many lie above and below, the dates of
the largest, and how many fall into the most recent stretch (one horizon or one season,
whichever is longer). For a single series the report draws the series with those values marked.

The score is 1 when 0.5% of the points or fewer are unusual and 0 when 5% or more are.

## How to read the number

- **`outlier_share` near 0:** the series is steady. Pure noise gives almost none.
- **A handful, with dates you recognise:** events. A promotion, a holiday, a strike.
- **`n_above` only, or `n_below` only:** one kind of event. Spikes up are often promotions or
  double bookings. Drops to zero are often stock-outs or missing data written as 0.
- **`recent_outliers` above 0:** the last test periods hold a spike. Every model will look
  worse on them, and a naive forecast will repeat the spike.
- **A share of several percent:** the series is jumpy by nature, or its noise has heavy tails.
  Then no single value is the problem, and a forecast needs a wide range.

## Pitfalls

- **Unusual is not wrong.** The check cannot tell an error from an event. Only someone who
  knows the business can.
- **A change of level is not an outlier.** A series that jumps and stays is a
  [structural break](structural-breaks.md). The first few values after the jump may be marked
  until the running median catches up.
- **Runs of unusual values hide each other.** If more than half of a window is unusual, the
  median follows them, and they pass.
- **Series with many zeros.** When more than half of the steps are exactly zero, the noise is
  measured from the whole spread instead, and about 1% of the points are marked by chance. Read
  `ts.intermittency` first.
- **The season must be right.** With a wrong season length, every peak of the true season
  looks unusual.

## Further reading

- Hyndman and Athanasopoulos, *Forecasting: Principles and Practice*, 3rd edition, section
  13.9, "Dealing with outliers and missing values": <https://otexts.com/fpp3/missing-outliers.html>
- Chen and Liu (1993), "Joint estimation of model parameters and outlier effects in time
  series", *Journal of the American Statistical Association*.
- Reference page: [unusual values in the series](../checks/ts.outliers.md)
