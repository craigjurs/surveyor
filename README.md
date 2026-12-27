<p align="center">
  <img src="docs/assets/logo.png" alt="Surveyor logo: striped lines that form an S inside a circle" width="180">
</p>

# Surveyor

**Data readiness tools for AI agents**

Surveyor is an AI-first Python package: a set of checks and skills that your AI agent uses to find
out whether a dataset is ready for what you plan to build on it. Ask "Is customers.csv good enough to
predict churn?" The agent runs the survey and explains what it found: a score from 0 to 1, a grade, a
GO / CAUTION / NO-GO verdict, and the evidence behind each check in plain language.

Builders survey the land before they pour a foundation. Surveyor does the same for your data.

The checks are ordinary code, so the numbers are measured, not guessed by the AI. To start,
[install the skills for your assistant](#use-it-with-an-ai-assistant). You can also run every check
yourself, from the command line or Python.

**Status: 0.5.0, not published yet.** This version checks data quality, such as missing values and
duplicates. If you say what you want to predict, it also checks the target: whether there is a pattern
to learn, whether a column gives the answer away, whether the classes are balanced, and whether more
rows would help. It checks coverage too: empty regions inside the data, crowded regions, and
combinations of categories that are missing. And it checks information: how many independent
directions the columns have, which features repeat each other, and how much each one says about
the target. For a series over time it checks whether the history can be forecast: gaps,
length, season, noise, and columns that give the future away. For a table without a target it
checks whether the rows form natural groups. For text that a language model will be
trained on or will search in, it checks whether the text is whole, how much of it repeats,
whether it holds secrets or personal data, and which subjects it covers.

## Try it

You need Python 3.10 or later.

```bash
git clone https://github.com/craigjurs/surveyor.git
cd surveyor
pip install -e .
surveyor scan tests/data/iris.csv --task classification --target species
```

```
GO  score 0.82  grade B  confidence 0.55
  pass    1.00  quality.cardinality: 0 of 1 category column with too many levels; on average 0.0% of the rows are in rare levels.
  pass    1.00  quality.constant: Every column varies.
  pass    1.00  quality.duplicates: 1 exact duplicate of an earlier row (0.7%), and 1 (0.7%) if you ignore IDs and time.
  pass    1.00  quality.missing: No values are missing.
  pass    1.00  quality.outliers: 0.0% of the values in 4 continuous columns are outliers, on average.
  warn    0.49  quality.size: The dataset has 150 rows and 4 usable features, or 38 rows for each feature.
  pass    1.00  quality.types: No column has a type problem.
  warn    0.58  target.balance: 3 classes; the smallest has 50 rows (33.3%).
  pass    1.00  target.label_consistency: 0 rows (0.0%) share all features with a row that has a different target.
  warn    0.33  target.leakage: 2 features to check. The best single feature, petal length (cm), reaches AUC 0.988.
  skipped    -  target.learning_curve: Skipped: needs at least 200 rows with a target
  warn    0.80  target.sample_sufficiency: The smallest class has 50 rows for 4 encoded features: 12.5 for each. 20 or more is comfortable.
  pass    1.00  target.signal: A quick model reaches AUC 0.98, where 0.50 is guessing.
  pass    1.00  target.validity: 150 rows with a target; 0.0% have none.
  1 more for other tasks: see 'surveyor tasks' and --task.
Wrote surveyor-report.json
Wrote surveyor-report.html
```

From Python:

```python
from surveyor import survey

report = survey("tests/data/iris.csv", task="classification", target="species")
print(report.overall.verdict.value, report.overall.score)
report.to_html("report.html")
```

It reads CSV, TSV, text, JSON and JSON Lines files, and pandas DataFrames. Parquet and Excel need
`pip install -e ".[io]"`.

Use `task="regression"` to predict a number. Without a task, the quality, coverage and information
checks run.

To forecast a series, name the time column and say how many steps ahead you need:

```bash
surveyor scan sales.csv --task forecasting --target units --time day --horizon 14
```

The report then says whether the time steps are regular, where periods are missing, whether the
history is long enough for that horizon, how much of the series is pattern and how much is noise,
what the simplest forecasts achieve, which values stand apart from the rest, and whether another
column holds the answer. The HTML report draws the series with its trend and seasonal pattern. For many series
in one table, name the column that tells them apart with `--groups store`.

To look for groups in a table with no target, use `--task clustering`. The report says whether
the rows bunch at all, how many groups there are by three methods, and whether the same groups
come back from a different part of the data, and draws a numbered map of them.

### Text for a language model

Surveyor also reads text: a folder of documents, or a file with one record on each line. Say
what the text is for. `finetune` is for prompt and response pairs that a model will be trained
on. `rag` is for documents that a model will search in to answer questions (retrieval).

```bash
surveyor scan answers.jsonl --task finetune
surveyor scan handbook/ --task rag --queries questions.txt
```

In a folder it reads text, Markdown, HTML, code, PDF (with the extra `genai`), and Word,
PowerPoint and Excel files, and it counts the files it could not read, by reason. The report
says how many records are empty or broken, how long they are in tokens, how many are copies
or near copies, how many hold an email address, a card number or another kind of personal
data, and how evenly they spread over subjects. A key or a password in the text makes the
verdict NO-GO for fine-tuning, because a trained model can't forget it. With `--queries` you
give the questions you expect, one on each line, and the report lists those that nothing in
the corpus comes close to. With `--eval` you give the set you will test the model with, and
the report says how much of it is already in the training text.

Everything runs on your machine. No check sends text anywhere or downloads a model, and the
report holds counts and record numbers, never the text of a record. The method behind each
check is explained in `docs/concepts/`, starting with
[embeddings](docs/concepts/embeddings.md) and the [glossary](docs/concepts/glossary.md).

To compare with the data the model will meet later, give a sample of it with `reference=` or
`--reference`: the report then says which part of that data your rows don't cover. If several
rows belong to one customer, patient or shop, name that column with `groups=` or `--groups`, so that
the checks don't test on someone they have already seen.

If the report warns that a strong column may give the answer away, look at when that column is
recorded. Once you know it's fine, name it with `--checked-columns` or `checked_columns=`, and it stops
counting.

## Commands

| Command | What it does |
|---|---|
| `surveyor scan DATA` | Survey a file or a table; write JSON and HTML reports |
| `surveyor profile DATA` | Show column types and likely roles; run no checks |
| `surveyor checks list` | List the checks |
| `surveyor explain CHECK_ID` | Explain one check |
| `surveyor tasks` | List task types and their fields |
| `surveyor schema` | Show the report's JSON Schema |
| `surveyor version` | Show versions |
| `surveyor digest REPORT` | Summarise a report, most important findings first |
| `surveyor diff A B` | Compare two reports, for example before and after a fix. With `--from SINK`, compare two stored runs |
| `surveyor skills install` | Install the agent skills (see below) |

Every command takes `--json` and then prints one JSON document to stdout. `scan` exits with 0 on
success, 1 if the score is below `--fail-under`, 2 for a usage or input error, and 3 for an
internal error.

Each command has a Python function that returns the same content: `surveyor.survey()`,
`profile_data()`, `list_checks()`, `explain()`, `tasks()`, `report_schema()`, `version_info()`,
`digest()`, `diff()`, and `surveyor.skills.install()`, `list_skills()`, `path()` and
`instructions()`.

## Tables in Databricks

`DATA` can be a Unity Catalog table, named `uc://catalog.schema.table`. In Python it can also be a
Spark DataFrame.

```bash
surveyor scan uc://main.sales.orders --task classification --target churned
```

```python
report = surveyor.survey("uc://main.sales.orders", task="classification", target="churned")
report                                  # in a notebook, this shows the report
report.write_to("uc://main.surveyor")   # optional: keep the result in two tables
```

Surveyor only reads the table, and reads it as you. A table with more than 1,000,000 rows is
sampled the same way every time, and the report says so. In a Databricks notebook nothing more is
needed. From your own computer, install `data-surveyor[databricks]` and name a SQL warehouse.
[Surveyor in Databricks](docs/databricks.md) has the steps, and
[Sampling large tables](docs/concepts/sampling-large-tables.md) explains the method.

This part has been tested with stand-ins for Databricks and on a local Spark session. It has not
run against a real workspace yet.

## Use it with an AI assistant

Surveyor measures. Three skills teach an assistant how to use those measurements:

| Skill | What the assistant does with it |
|---|---|
| `surveyor-survey` | Works out the task with you, runs the survey on the data as it is |
| `surveyor-interpret` | Explains the report in plain language, and checks every number it quotes |
| `surveyor-investigate` | Follows up one finding, such as leakage or duplicates, with a playbook |

The skills come with the package, so they always match its version.

```bash
surveyor skills install --host claude-code              # for you, in ~/.claude/skills
surveyor skills install --host codex --scope project    # for this repository
surveyor skills install --host genie-code               # your Databricks user folder
surveyor skills install --dest some/folder              # anywhere else
```

`--dry-run` shows what would be written. Installing into Databricks from a laptop needs
`pip install "data-surveyor[databricks]"` and a sign-in (`databricks auth login`).
If your assistant doesn't load skills, `surveyor skills instructions` prints the same guidance as
one file for its instruction file, for example `AGENTS.md`.

Then ask in your own words: "Is customers.csv good enough to predict churn?"

Each assistant has a short checklist that shows it works: [Claude Code](docs/hosts/claude-code.md)
(passed), [Codex](docs/hosts/codex.md) and [Genie Code](docs/hosts/genie-code.md) (not run yet).

## Privacy

Reports hold totals, rates and column names, never rows. Category labels seen in fewer than 5 rows
are masked, and cell values are removed from error messages. A report on text shows no text of a record.
A found email address or key appears masked: its first and last character stay, and stars
stand for the rest.

## Develop

```bash
uv venv && source .venv/bin/activate && uv pip install -e ".[dev,io,viz]"
pytest -m "not network"
ruff check . && ruff format --check . && mypy src
python scripts/trace.py
python scripts/sync_skills.py --check
python -m benchmarks.run --offline
```

The specifications in [`specs/`](specs/README.md) are the source of truth. Start with
[how scoring works](docs/concepts/scoring.md), [how to read a report](docs/concepts/reading-a-report.md)
and the [list of checks](docs/checks/README.md). The [glossary](docs/concepts/glossary.md) explains
the statistical words of a report in plain language, with links for further reading.

## Licence

[Apache-2.0](LICENSE)
