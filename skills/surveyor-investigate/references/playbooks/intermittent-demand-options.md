# Intermittent demand options

## When to use

`ts.intermittency` did not pass: more than 30% of the periods are zero. The evidence holds
`zero_share`, `adi` (periods per period with demand), `cv2` (how much the sizes vary) and
`class`: smooth, erratic, intermittent or lumpy. For many series it holds the count of each
class.

## Questions to answer

1. What does a zero mean: no demand, no stock, shop closed, or no record?
2. Is the series sporadic at every step size, or only at this one?
3. What is the forecast for? A stock level needs a range ("how much covers 95% of weeks"), not
   an average.
4. For many series: which share of the total volume sits in the sporadic ones?

## Steps

Read the class and the numbers.

```python
import json
report = json.load(open(REPORT))
ev = {r["check_id"]: r["evidence"] for r in report["results"]}["ts.intermittency"]
ev["class"], ev["zero_share"], ev["adi"], ev["cv2"]
```

Check that zeros are zeros. Missing rows are counted by `ts.gaps`, not here.

```python
import pandas as pd
df = pd.read_csv(DATA, parse_dates=[TIME]).sort_values(TIME)
y = df.set_index(TIME)[TARGET]
(y == 0).mean(), y.isna().mean()
zero_runs = (y == 0).astype(int).groupby((y != 0).cumsum()).sum()
zero_runs.describe()                                          # long runs: out of stock, or closed?
```

Long runs of zeros that start and end sharply are usually stock-outs or closures, not demand.

See whether a coarser step removes the problem.

```python
for step in ("W", "MS"):
    coarse = y.resample(step).sum()
    print(step, round((coarse == 0).mean(), 2), len(coarse))
```

For many series, weigh the classes by volume.

```python
total = df.groupby(ID)[TARGET].sum()
zero = df.groupby(ID)[TARGET].apply(lambda s: (s == 0).mean())
total[zero > 0.3].sum() / total.sum()                         # share of volume that is sporadic
```

## What to report

- Class, zero share, ADI and CV².
- What a zero means, from the person or marked as your assumption.
- Zero share at coarser steps (exploratory).
- For many series: how many are sporadic and what share of the volume they carry.

## Fix options

- **Forecast at a coarser step.** Right when the decision can be made by week or month. Often
  the whole fix.
- **Croston's method, or its variants SBA and TSB.** They forecast the size of an order and the
  time between orders separately. Right for the intermittent class. TSB also handles items that
  are dying out.
- **A count model, or a tree model with a Tweedie loss.** Right when other columns explain
  demand, or when there are many series to learn from together.
- **Forecast a range from past demand over the lead time.** Right for stock decisions on lumpy
  items, where no average is useful.
- **Mark stock-outs and closures as missing, not zero.** Right when zeros are not demand.
  Otherwise the model learns that demand vanishes.
- **Judge with scaled errors or with the cost of the decision.** Never with a percentage error,
  which is undefined at zero.

## Stop when

You know what a zero means, which class the series is in, and whether a coarser step makes it
ordinary. Do not fit a forecasting model here.
