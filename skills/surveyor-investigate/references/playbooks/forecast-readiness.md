# Forecast readiness

## When to use

One of these did not pass, or the person asks whether the series can be forecast at all:

- `ts.history`: too little history for the horizon (`backtest_folds`, `history_to_horizon`,
  `complete_seasons`, and `cold_start_share` for many series).
- `ts.forecastability`: the series looks like noise (`spectral_entropy` near 1).
- `ts.baseline_backtest`: even the best simple forecast is far off at the horizon (`best_mase`).
- `ts.seasonality_trend`: has no score. Use its numbers (`seasonal_strength`, `trend_strength`,
  `stationarity`, `suggested_differences`) to choose a kind of model.

## Questions to answer

1. Is the horizon the one the decision needs, or was it a guess? A shorter horizon changes
   every number here.
2. Does the series have something that repeats: a season, a trend, a memory of its last values?
3. What does the best simple forecast achieve, and is that already good enough for the
   decision?
4. For many series: is the problem everywhere, or in a tail of short or noisy series?
5. Are there columns that could explain what the series alone can't?

## Steps

Read the numbers together. Each one alone can mislead.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}
h, m = report["task"]["horizon"], report["task"]["season_length"]
{k: ev["ts.history"].get(k) for k in ("n_obs", "backtest_folds", "history_to_horizon", "complete_seasons")}
{k: ev["ts.forecastability"].get(k) for k in ("spectral_entropy", "acf_lag_1", "acf_lag_m", "ljung_box_p")}
ev["ts.baseline_backtest"].get("models")
{k: ev["ts.seasonality_trend"].get(k) for k in ("seasonal_strength", "trend_strength", "stationarity")}
```

Read them like this:

- Entropy low, lag-1 autocorrelation above 0.9, best baseline `naive` with a MASE near or above
  1: the series wanders. It has memory and no pattern. Forecast changes, expect wide ranges.
- Entropy high, Ljung-Box p-value above 0.05: noise. No model of the series alone will help.
- Seasonal strength high, best baseline `seasonal_naive` with a MASE below 1: a seasonal model
  has a good start.
- `best_mase` high while the seasonal strength is high: look for a second, longer season.

See how the answer moves with the horizon.

```python
import pandas as pd, surveyor
df = pd.read_csv(DATA)
for horizon in (1, max(1, h // 2), h):
    r = surveyor.survey(df, task={**report["task"], "horizon": horizon})
    s = {c.check_id: c.score for c in r.results}
    print(horizon, s["ts.history"], s["ts.baseline_backtest"])
```

For many series, look at the weak tail that the evidence lists.

```python
ev["ts.history"].get("cold_start_share"), ev["ts.history"].get("score_distribution")
ev["ts.history"].get("worst_series")                          # codes, unless IDs were allowed
```

## What to report

- Horizon, frequency and season length as used.
- Folds possible, entropy, best baseline and its MASE, season and trend strength.
- Your reading in one sentence: seasonal, trending, wandering, or noise.
- How the scores move with a shorter horizon (exploratory).
- For many series: how large the weak tail is.

## Fix options

- **Shorten the horizon.** Right when the decision allows it. It is the cheapest fix.
- **Forecast at a coarser step.** Weeks instead of days. Noise averages out, and short or
  sporadic series become usable.
- **Collect more history.** Right when `complete_seasons` is below 3. Nothing else replaces
  seeing a season several times.
- **Use the baseline.** Right when its error is acceptable. A model that can't beat it is not
  worth its upkeep.
- **Bring columns that explain the series** (prices, promotions, weather, calendar). Right when
  the series alone is noise and the person knows what drives it. Check each with
  `ts.exogenous_leakage`.
- **Pool short series.** One model across all series, or forecast a group and split it. Right
  for the cold-start tail.
- **Drop the plan to forecast this series.** Right when it is noise and nothing explains it.
  Plan with a range from its past spread instead.

## Stop when

You can say what kind of series this is, what the simple forecast achieves at the needed
horizon, and which option fits. Do not fit a forecasting model here.

When the person goes on to build one, hand them the working order from the concept page
`forecasting-good-practice`: fix the test first (forecasts from several past dates, never a
random split), keep the simple forecasts in every comparison, choose two or three kinds of
model from what the report shows, average them, and give a range with each forecast.
