# Reference datasets

Real datasets with known flaws, used to test Surveyor in every phase.

Five of them come in pairs. `dirty.csv` holds the errors and `clean.csv` is the corrected version, so
a cell that differs between the two is a known error. That makes an answer key:

```bash
python -m benchmarks.reference hospital
```

It prints, for each column, how many cells are wrong and what Surveyor reports for both files.

Not every difference is a real error. The clean `tax` file writes `9` for `9.0` and drops the first
zero of ZIP codes such as `01907`, and the clean `beers` file has an empty cell for `N/A`. Read the
counts for those columns with that in mind.

| Dataset | Rows × columns | Wrong cells | Known flaws | In git |
|---|---|---|---|---|
| `hospital` | 1,000 × 20 | 2.5% | Typos: letters and digits replaced by `x` | yes |
| `flights` | 2,376 × 7 | 29.6% | Times that are missing, differ by source or are written differently | yes |
| `beers` | 2,410 × 11 | 16.4% | Units in number columns, state written into the city | yes |
| `movies` | 7,390 × 17 | 6.1% | Numbers written as text, several values in one cell | no |
| `tax` | 200,000 × 15 | 4.0% | Wrong states and stray characters, in made-up data | no |
| `titanic` | 1,309 × 14 | no key | Missing ages, cabins and more | yes |
| `adult` | 32,561 × 15 | no key | Missing values written as `?`, 24 repeated rows | no |
| `walmart` | 58,230 × 5 | no key | 30 daily series. The shops are shut on each 25 December | yes |
| `tourism` | 24,320 × 5 | no key | 304 quarterly series, many of them noisy and some with zeros | yes |

To download the other three into this folder, where git ignores them:

```bash
python -m benchmarks.reference
```

`datasets.toml` holds each download address and SHA-256. A file that doesn't match its hash is
refused. The files are exactly as published, apart from a line of column names on top of `adult.csv`,
which comes without one, and the two tables of series, which are built as described below.

## The two tables of series

`walmart` and `tourism` are for the forecasting checks. Both are hierarchies: the series add up,
level by level, to one total. Neither has a clean and a dirty file. Their answer key is what is
known about them, below, and two tests in `tests/unit/test_benchmarks.py` hold Surveyor to it.

### `walmart/sales.csv`

Units sold each day in ten Walmart shops, from 2011-01-29 to 2016-05-22 (1,941 days), by `state`
(CA, TX, WI), `store` (10) and `category` (FOODS, HOBBIES, HOUSEHOLD): 30 series. It is the data
of the M5 forecasting competition with the 30,490 items of a shop added up to their category,
which takes 120 MB down to 1.8 MB. `walmart/calendar.csv` has what is known ahead of each day:
weekday, 162 days with an event such as a holiday, and the days of food assistance in each state.
It runs 28 days past the last day of sales.

What is known:

- **The shops are shut on 25 December.** The total of all shops is between 11 and 20 units on
  each of the five Christmas Days, against 33,830 on a median day. `ts.outliers` names exactly
  those five dates as the largest unusual values of the total.
- **A week is the season.** Saturday and Sunday sell 1.2 times the average day, Tuesday to
  Thursday 0.87 to 0.88 times. Surveyor infers daily data with a season of 7.
- **Sales grow.** The average day goes from 26,281 units in 2011 to 41,835 in 2016.
- **No day is missing** in any series.
- **The lower the level, the harder the forecast**, which is why a hierarchy is forecast at
  several levels and reconciled. Surveyor, 28 days ahead:

  | Level | Series | Verdict | Overall | `ts.forecastability` |
  |---|---|---|---|---|
  | total | 1 | GO | 0.93 | 1.00 |
  | state | 3 | GO | 0.92 | 0.81 |
  | store | 10 | GO | 0.87 | 0.73 |
  | store and category | 30 | CAUTION | 0.84 | 0.41 |

```bash
surveyor scan data/reference/walmart/sales.csv --task forecasting --target units --time date --horizon 28 --groups store --groups category
```

### `tourism/tourism.csv`

Overnight trips of Australians within Australia, in thousands, for each quarter from 1998 to
2017 (80 quarters), by `state` (8), `region` (76) and `purpose` of travel (Business, Holiday,
Visiting, Other): 304 series. It is the table of the textbook "Forecasting: Principles and
Practice" (third edition), where it is the worked example for hierarchies.

What is known:

- **A year is the season.** The first quarter, the summer holidays, has 1.05 times the trips of
  an average quarter and the third 0.96 times. Surveyor infers quarterly data with a season of 4.
- **The level changes.** The total is lowest in 2009 and ends 28% above its first year.
  Surveyor finds four changes of level in the total.
- **Small series are mostly noise.** 1,547 of the 24,320 values are zero, and the spectral
  entropy of a typical series of one region and purpose is 0.87. Surveyor, 4 quarters ahead
  (at the lowest level it looks at 200 of the 304 series, its limit for one survey):

  | Level | Series | Verdict | Overall | `ts.forecastability` |
  |---|---|---|---|---|
  | total | 1 | GO | 0.89 | 0.82 |
  | state | 8 | GO | 0.88 | 0.62 |
  | region and purpose | 304 | CAUTION | 0.82 | 0.16 |

```bash
surveyor scan data/reference/tourism/tourism.csv --task forecasting --target trips --time quarter --horizon 4 --groups region --groups purpose
```

To build both tables again from their sources (48 MB and 0.7 MB to download):

```bash
python -m benchmarks.reference_series
```

It checks each download and each table it writes against the SHA-256 in `datasets.toml`.

## Sources and licences

| Dataset | Source | Licence |
|---|---|---|
| `hospital`, `flights`, `beers`, `movies`, `tax` | [BigDaMa/raha](https://github.com/BigDaMa/raha/tree/7be1334b8c7bbdac3f47ef514fb3e1e8c5fc181c/datasets), folder `datasets` (`movies_1` there) | The repository is Apache-2.0. It says nothing separate about the data |
| `titanic` | [hbiostat.org](https://hbiostat.org/data/), `titanic3` | "Permission is granted to anyone wishing to use the data sets provided here", with credit |
| `adult` | [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/2/adult) | CC BY 4.0 |
| `walmart` | [Zenodo record 12636070](https://zenodo.org/records/12636070), a copy of the files of the Kaggle competition "M5 Forecasting - Accuracy" | The record is marked CC BY 4.0. We could not read the rules of the competition on Kaggle, and the organisers' repository states no licence |
| `tourism` | [`tourism.xlsx`](https://OTexts.com/fpp3/extrafiles/tourism.xlsx) of "Forecasting: Principles and Practice"; the figures are from Tourism Research Australia | None stated for the data |

Why three aren't in git: `movies` contains film descriptions whose own licence we couldn't
confirm, and `tax` (29 MB) and `adult` (4 MB) are large.

For `walmart` and `tourism` we found no written permission to publish copies. The owner of this
repository decided on 2026-12-26 to keep them here, reduced and with credit. If you hold rights
in either and want it removed, open an issue.

`hospital`, `flights` and `beers` were collected from other places before Raha published them. We
found no separate terms for `flights`.

Credits:

- Mahdavi et al., "Raha: A Configuration-Free Error Detection System", SIGMOD 2019.
- Data obtained from http://hbiostat.org/data courtesy of the Vanderbilt University Department of
  Biostatistics.
- Makridakis, S., Spiliotis, E. and Assimakopoulos, V. (2022). "M5 accuracy competition:
  Results, findings, and conclusions", International Journal of Forecasting 38(4). Data made
  available by Walmart.
- Hyndman, R.J. and Athanasopoulos, G. (2021). "Forecasting: Principles and Practice", 3rd
  edition, OTexts. Data from Tourism Research Australia.
- Becker, B. and Kohavi, R. (1996). Adult [Dataset]. UCI Machine Learning Repository.
  https://doi.org/10.24432/C5XW20
