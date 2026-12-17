# Surveyor

Surveyor checks whether a dataset is fit for what you plan to build on it. You give it data and it
returns a score from 0 to 1, a grade, a GO / CAUTION / NO-GO verdict, and the evidence behind each
check in plain language.

**Status: 0.0.1, not published.** This version is the frame: the check contract, scoring, reports,
the command line and the test kit. It has one placeholder check, which counts rows. Real data
quality checks arrive in the next phase, so don't use its verdicts for decisions yet.

## Try it

You need Python 3.10 or later.

```bash
git clone https://github.com/craigjurs/surveyor.git
cd surveyor
pip install -e .
surveyor scan tests/data/iris.csv
```

```
NO-GO  score 0.12  grade F  confidence 0.14
  fail    0.12  meta.row_count: The dataset has 150 rows and 5 columns.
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

This version reads CSV files and pandas DataFrames.

## Commands

| Command | What it does |
|---|---|
| `surveyor scan PATH` | Survey a file; write JSON and HTML reports |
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
uv venv && source .venv/bin/activate && uv pip install -e ".[dev,viz]"
pytest -m "not network"
ruff check . && ruff format --check . && mypy src
python scripts/trace.py
python -m benchmarks.run --offline
```

The specifications in [`specs/`](specs/README.md) are the source of truth. Start with
[how scoring works](docs/concepts/scoring.md) and [how to read a report](docs/concepts/reading-a-report.md).

## Licence

[Apache-2.0](LICENSE)
