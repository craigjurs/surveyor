# Intermittent demand

## In one sentence

Demand is intermittent when most periods are zero and a sale comes only now and then, which
breaks the forecasting methods and error measures made for series that always have a value.

## Analogy

A village shop sells bread every day and a wheelbarrow twice a year. Forecasting bread is
about how many. Forecasting wheelbarrows is about when, and "0.005 wheelbarrows tomorrow" is a
correct average and a useless order.

## How Surveyor uses it

`ts.intermittency` runs on series that never go below zero. It computes

- **zero share:** the share of periods with no demand,
- **ADI** (average demand interval): periods divided by periods with demand. 1 means demand in
  every period, 5 means one in five,
- **CV²:** the squared coefficient of variation of the sizes when there is demand. It says how
  much the size of an order varies.

Two cuts sort a series into four classes (Syntetos and Boylan):

| | Sizes steady (CV² < 0.49) | Sizes vary (CV² ≥ 0.49) |
|---|---|---|
| **Often (ADI < 1.32)** | smooth | erratic |
| **Seldom (ADI ≥ 1.32)** | intermittent | lumpy |

When the zero share is 0.3 or less, the check only informs. Above that it is scored: 1 at 0.3
and 0 at 0.9. A low score does not mean the data is bad. It means that standard methods and
standard error measures will mislead you.

## How to read the number

- **smooth:** ordinary methods work.
- **erratic:** demand in most periods, of very different sizes. Forecast a range, not a number.
- **intermittent:** many zeros, similar sizes. Croston-type methods fit.
- **lumpy:** many zeros and very different sizes. The hardest case. Consider forecasting a
  total over a longer period instead.

## Pitfalls

- **A zero can be "nothing sold" or "nothing recorded".** A missing row and a zero are not the
  same. Check `ts.gaps` first.
- **A zero can also be "nothing in stock".** Then the series shows sales, not demand.
- **Percentage errors are undefined at zero.** Use scaled errors (see [MASE](mase-and-baselines.md)).
- **A forecast of all zeros can win on mean absolute error.** Judge by what the forecast is for,
  such as the service level it gives.
- **Adding periods together helps.** Daily lumpy demand is often smooth by week.

## Further reading

- Croston (1972), "Forecasting and stock control for intermittent demands", *Operational
  Research Quarterly*.
- Syntetos and Boylan (2005), "The accuracy of intermittent demand estimates", *International
  Journal of Forecasting*.
- Reference page: [intermittency](../checks/ts.intermittency.md)
