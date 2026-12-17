# Surveyor

Surveyor checks whether a dataset is fit for what you plan to build on it. You give it data and it
returns a score from 0 to 1, a grade, a GO / CAUTION / NO-GO verdict, and the evidence behind each
check in plain language.

**Status: 0.0.2, not published.** This version checks basic data quality: missing values, duplicates,
outliers, constant columns, rare categories, column types and size. It doesn't yet look at your
target or ask whether the data covers the cases you care about, so a GO means "clean enough to work
with" and no more.

## Try it

You need Python 3.10 or later.

```bash
git clone https://github.com/craigjurs/surveyor.git
cd surveyor
pip install -e .
surveyor scan tests/data/iris.csv
```

```
GO  score 0.92  grade A  confidence 0.17
  pass    1.00  quality.cardinality: 0 of 1 category column with too many levels; on average 0.0% of the rows are in rare levels.
  pass    1.00  quality.constant: Every column varies.
  pass    1.00  quality.duplicates: 1 exact duplicate of an earlier row (0.7%), and 1 (0.7%) if you ignore IDs and time.
  pass    1.00  quality.missing: No values are missing.
  pass    1.00  quality.outliers: 0.0% of the values in 4 continuous columns are outliers, on average.
  warn    0.44  quality.size: The dataset has 150 rows and 5 usable features, or 30 rows for each feature.
  pass    1.00  quality.types: No column has a type problem.
Wrote surveyor-report.json
Wrote surveyor-report.html
```

From Python:

```python
from surveyor import survey

report = survey("tests/data/iris.csv")
print(report.overall.verdict.value, report.overall.score)
report.to_html("report.html")
```

It reads CSV, TSV, text, JSON and JSON Lines files, and pandas DataFrames. Parquet and Excel need
`pip install -e ".[io]"`.

## Commands

| Command | What it does |
|---|---|
| `surveyor scan PATH` | Survey a file; write JSON and HTML reports |
| `surveyor profile PATH` | Show column types and likely roles; run no checks |
| `surveyor checks list` | List the checks |
| `surveyor explain CHECK_ID` | Explain one check |
| `surveyor tasks` | List task types and their fields |
| `surveyor schema` | Show the report's JSON Schema |
| `surveyor version` | Show versions |

Every command takes `--json` and then prints one JSON document to stdout. `scan` exits with 0 on
success, 1 if the score is below `--fail-under`, 2 for a usage or input error, and 3 for an
internal error.

## Privacy

Reports hold totals, rates and column names, never rows. Category labels seen in fewer than 5 rows
are masked, and cell values are removed from error messages.

## Develop

```bash
uv venv && source .venv/bin/activate && uv pip install -e ".[dev,io,viz]"
pytest -m "not network"
ruff check . && ruff format --check . && mypy src
python scripts/trace.py
python -m benchmarks.run --offline
```

The specifications in [`specs/`](specs/README.md) are the source of truth. Start with
[how scoring works](docs/concepts/scoring.md), [how to read a report](docs/concepts/reading-a-report.md)
and the [list of checks](docs/checks/README.md).

## Licence

[Apache-2.0](LICENSE)
