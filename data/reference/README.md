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

To download the other three into this folder, where git ignores them:

```bash
python -m benchmarks.reference
```

`datasets.toml` holds each download address and SHA-256. A file that doesn't match its hash is
refused. The files are exactly as published, apart from a line of column names on top of `adult.csv`,
which comes without one.

## Sources and licences

| Dataset | Source | Licence |
|---|---|---|
| `hospital`, `flights`, `beers`, `movies`, `tax` | [BigDaMa/raha](https://github.com/BigDaMa/raha/tree/7be1334b8c7bbdac3f47ef514fb3e1e8c5fc181c/datasets), folder `datasets` (`movies_1` there) | The repository is Apache-2.0. It says nothing separate about the data |
| `titanic` | [hbiostat.org](https://hbiostat.org/data/), `titanic3` | "Permission is granted to anyone wishing to use the data sets provided here", with credit |
| `adult` | [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/2/adult) | CC BY 4.0 |

Why three aren't in git: `movies` contains film descriptions whose own licence we couldn't
confirm, and `tax` (29 MB) and `adult` (4 MB) are large.

`hospital`, `flights` and `beers` were collected from other places before Raha published them. We
found no separate terms for `flights`.

Credits:

- Mahdavi et al., "Raha: A Configuration-Free Error Detection System", SIGMOD 2019.
- Data obtained from http://hbiostat.org/data courtesy of the Vanderbilt University Department of
  Biostatistics.
- Becker, B. and Kohavi, R. (1996). Adult [Dataset]. UCI Machine Learning Repository.
  https://doi.org/10.24432/C5XW20
