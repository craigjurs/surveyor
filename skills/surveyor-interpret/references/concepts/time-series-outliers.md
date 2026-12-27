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

### What the check is for

`ts.outliers` answers one question: **how many points of this series are exceptional, and when
did they happen?** You want to know that before you forecast, for three reasons.

- A model that is trained on a spike tries to explain it, and bends its season or its trend to
  do so.
- An error measure that includes a spike is dominated by it. One day that is off by 30,000
  units outweighs a month of days that are off by 500.
- A naive forecast repeats a spike that lies in the last week.

### What it is not: a measure of noise

It is easy to take this check for a measure of how noisy a series is. It is not.

- **Noise** is the wobble that every point has. A series can be very noisy and hold no unusual
  value at all, because each point is as wild as its neighbours. `ts.forecastability` measures
  how much of a series is noise.
- **An unusual value** is a single point that is far outside the wobble of the points around
  it.

The check does measure the noise, and uses it only as a yardstick: "unusual" means "many times
further from the expected value than the noise explains". A noisy series has a long yardstick
and a quiet series a short one, so the same jump of 500 units can be unusual in one series and
ordinary in another.

### The four steps, with the daily sales of ten Walmart shops as the example

The example is the total of `data/reference/walmart/sales.csv`: 1,941 days, about 34,000 units
on a median day.

**Step 1. Take the season out.** Saturdays sell 1.2 times the average day and Tuesdays 0.87
times. Without this step every Saturday would look high. Surveyor uses the STL decomposition
of the statsmodels library (see [STL](stl-decomposition.md)) and subtracts the seasonal part.
What is left is the series as it would be if every weekday were alike.

**Step 2. Draw the expected level.** For each day, take the days around it (one season, at
least 7) and take their median, the middle value when they are sorted. This gives a line that
follows the slow rise of sales from 26,000 to 42,000 units. A median is used and not an
average because one extreme day can't move it: the middle of seven values stays the middle
when one of them drops to 13.

**Step 3. Measure the yardstick.** How far is a normal day from the day before? Surveyor takes
all day-to-day changes, finds their typical size with the median absolute deviation (the
middle of the sizes, which a few spikes hardly change), and writes it as a standard deviation.
This is the usual noise of the series, called `sigma`.

**Step 4. Mark what is too far out.** A day is unusual when its distance from the level is
more than 4.72 times `sigma`. In noise that follows the bell curve, that happens to about 1
point in 400,000, so a marked point is almost never chance.

**The result.** 7 of the 1,941 days are marked, 0.36%. Five of them are 25 December of 2011 to
2015, when the shops are shut and the total is between 11 and 20 units. Nobody told the check
about Christmas.

### From the count to the score

`outlier_share` is the number of marked points divided by the number of points. The score is 1
when 0.5% of the points or fewer are unusual (about 1 day in 200, so a few holidays cost
nothing) and 0 when 5% or more are (1 day in 20). In between it falls in a straight line. The
Walmart total, at 0.36%, scores 1. The two limits are a judgment of the authors, not a law.

The report also gives how many values lie above and below, the dates of the largest, and how
many fall into the most recent stretch (one horizon or one season, whichever is longer). For a
single series it draws the series with those values marked.

### Why not the remainder of the decomposition alone?

A decomposition splits a series into trend, season and remainder. It does not say which values
of the remainder are unusual, so a rule is needed on top in any case. The common rule (the
function `tsoutliers` of the R package forecast) marks a remainder beyond 3 interquartile
ranges from the quartiles. Surveyor uses STL for the season and its own steps 2 to 4 for the
rest, because the common rule marked too many ordinary days when we tried it with statsmodels:

| | Surveyor | STL remainder, robust fit, fixed season | STL remainder, plain fit |
|---|---|---|---|
| Clean series of 730 days with a weekly season: false marks | 0.1 | 0.3 | 0.0 |
| The same with heavy-tailed noise: false marks | 2.2 | 6.9 | 0.8 |
| 60 planted spikes: found | 98% | 100% | 50% |
| 15 small spikes (6 times the noise): found | 83% | 98% | 51% |
| Walmart total: days marked (5 are Christmas) | 7 | 80 | 18 |

(Averages of 12 series for each row but the last. With the season window that statsmodels
uses by default, the robust fit marked 12.8 days of a clean series and 169 Walmart days.)

The reasons are in how STL works. A robust fit ignores odd points when it draws trend and
season, which is right, and leaves a remainder that is tight around zero with long tails, so
quartiles read the noise as too small. A plain fit lets spikes leak into the trend and the
season, so they vanish from the remainder. The price of Surveyor's rule is in the fourth row:
it misses more of the small spikes. It prefers to miss a small one than to call 4% of the
Walmart days unusual.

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
