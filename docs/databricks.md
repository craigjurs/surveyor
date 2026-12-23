# Surveyor in Databricks

This page shows how to survey a Unity Catalog table, from a Databricks notebook or from your own
computer, and how to keep the results in tables.

> **Not yet run against a real workspace.** Everything here is tested with stand-ins for
> Databricks, and the Spark path is also tested on a local Spark session. The steps that need a
> workspace are listed in [the Genie Code checklist](hosts/genie-code.md) and are still open.

Surveyor only reads your data. It sends `SELECT`, `DESCRIBE` and `SHOW` statements and nothing
else. It reads as you, so the permissions, row filters and column masks of Unity Catalog apply.
It asks for no token and stores none.

## In a notebook

### 1. Install the package

```python
%pip install data-surveyor
dbutils.library.restartPython()
```

Surveyor accepts the pandas and NumPy that a Databricks runtime ships (from pandas 1.5 and NumPy
1.23), so this install leaves them alone. It adds what the runtime lacks, and it replaces
pydantic 1 with pydantic 2 for this notebook's session only.

If the notebook's Python stops starting after an install, with "A module that was compiled using
NumPy 1.x cannot be run in NumPy 2", pip brought a NumPy that the runtime's own libraries can't
load. Detach and re-attach the notebook, then install with limits:
`%pip install data-surveyor "numpy<2" "pandas<2.3"`. This happened on 2026-12-18 with a version of
Surveyor that still asked for pandas 2.

The install lasts as long as the notebook's session. After the notebook or its compute restarts,
run the install cell again. Don't add `--no-deps` to it: on a fresh session the runtime's own
pydantic 1 is back, and Surveyor fails on import ("cannot import name
'model_validator' from 'pydantic'"). The skills stay in the workspace folder and need no second
install.

Until the package is on PyPI, install it from the repository:

```python
%pip install "data-surveyor @ git+https://github.com/craigjurs/surveyor.git"
dbutils.library.restartPython()
```

### 2. Install the skills for Genie Code (once)

```python
import surveyor
surveyor.skills.install(host="genie-code")
```

This copies three skills to `/Workspace/Users/<you>/.assistant/skills`. Genie Code finds them
there. To install them for everyone, a workspace admin can pass
`scope="workspace"`, which writes to `/Workspace/.assistant/skills`.

Then ask Genie Code in your own words: "Is main.sales.orders ready for a churn model?"

### 3. Survey a table

```python
report = surveyor.survey(
    "uc://main.sales.orders", task="classification", target="churned"
)
report
```

A table is named `uc://<catalog>.<schema>.<table>`. Ending the cell with `report` shows the full
report in the notebook. `report.to_html()` and `report.to_json()` write files to
`./surveyor-work`, or to the folder in `SURVEYOR_WORK_DIR`.

You can also pass a Spark DataFrame, for example a filtered view of a table:

```python
recent = spark.table("main.sales.orders").where("order_date >= '2026-01-01'")
report = surveyor.survey(recent, task="classification", target="churned")
```

Don't call `.toPandas()` yourself on a large table. Surveyor counts the rows first and loads a
sample if there are too many.

### Files in a volume

A data file in a Unity Catalog volume is read by its path, like any file:

```python
report = surveyor.survey(
    "/Volumes/main/sales/landing/orders.parquet", task="classification", target="churned"
)
```

This works for CSV, Parquet, Excel and JSON files. The whole file is loaded, so the row
limit and the sampling of tables don't apply. For a large file, register it as a table and survey
the table.

Folders of documents (PDFs, Office documents, code) are for the text checks, which are not built
yet. This step has not been tried in a workspace yet. If it fails, the error message is what the
maintainers need.

### 4. Large tables

Surveyor loads up to 1,000,000 rows. A larger table is sampled by a hash of each row, so the
sample is the same every time. The report says what happened:

```python
report.dataset.total_rows, report.dataset.loaded_rows, report.dataset.sample_fraction
```

Change the limit with `config={"connectors": {"max_load_rows": 250_000}}`. To read an older
version of a Delta table, pass `table_version=12`.
[Sampling large tables](concepts/sampling-large-tables.md) explains the method and its limits.

Columns of type `ARRAY`, `MAP`, `STRUCT`, `VARIANT` and `BINARY` are left out, and the report
lists them under `dataset.warnings`.

### 5. Keep the results in tables

```python
report.write_to("uc://main.surveyor")
```

This appends to two Delta tables in the schema `main.surveyor` and creates them if they are
missing. You need `USE SCHEMA` and `CREATE TABLE` on that schema.

| Table | One row for | Main columns |
|---|---|---|
| `surveyor_runs` | each survey | `run_id`, `generated_at`, `source_ref`, `table_version`, `overall_score`, `grade`, `verdict`, `total_rows`, `sample_fraction`, `report_json` |
| `surveyor_checks` | each check of each survey | `run_id`, `check_id`, `score`, `severity`, `blocking`, `summary`, `evidence_json` |

Writing happens only when you ask for it. The tables hold totals, rates and column names, never
rows of your data, so they can be shared more widely than the data.

Compare two stored runs by their run IDs:

```python
surveyor.diff("3f2a9c1e5b7d4a60", "9b1c0d2e3f4a5b6c", sink="uc://main.surveyor")
```

How one table's score changed over time:

```sql
SELECT generated_at, table_version, overall_score, verdict
FROM main.surveyor.surveyor_runs
WHERE source_ref = 'uc://main.sales.orders'
ORDER BY generated_at
```

## From your own computer

An agent or a script outside Databricks reads through a SQL warehouse.

```bash
pip install "data-surveyor[databricks]"
```

```bash
databricks auth login --host https://<your-workspace>
```

```bash
export DATABRICKS_WAREHOUSE_ID=<the ID of a SQL warehouse>
```

```bash
surveyor scan uc://main.sales.orders --task classification --target churned --write-to uc://main.surveyor
```

The sign-in is the one the Databricks command line already uses: a profile from
`databricks auth login`, or `DATABRICKS_HOST` with a credential in the environment. You find the
warehouse ID on the warehouse's page under "Connection details". `DATABRICKS_HTTP_PATH` works in
its place.

The same options exist on the command line and in Python:

| Command line | Python |
|---|---|
| `surveyor scan uc://c.s.t --table-version 12` | `surveyor.survey("uc://c.s.t", table_version=12)` |
| `surveyor scan ... --write-to uc://c.s` | `report.write_to("uc://c.s")` |
| `surveyor profile uc://c.s.t` | `surveyor.profile_data("uc://c.s.t")` |
| `surveyor diff RUN_A RUN_B --from uc://c.s` | `surveyor.diff(RUN_A, RUN_B, sink="uc://c.s")` |
| `surveyor skills install --host genie-code` | `surveyor.skills.install(host="genie-code")` |

`--write-to` and `--from` also take a local folder. Surveyor then keeps the two tables as Parquet
files in it.

## When something fails

| Code | What it means | What to do |
|---|---|---|
| `PERMISSION_DENIED` | You may not read the table, or you aren't signed in | Ask the owner for `SELECT`, and `USE CATALOG` and `USE SCHEMA` on its parents. Or sign in again |
| `INPUT_NOT_FOUND` | No table has that name, or you may not see it | Check the three parts of the name |
| `INVALID_REFERENCE` | The name isn't `uc://catalog.schema.table` with plain names | Use letters, digits and underscores |
| `MISSING_EXTRA` | The Databricks packages aren't installed | `pip install "data-surveyor[databricks]"` |
| `CONFIG_ERROR` | No SQL warehouse is set | Set `DATABRICKS_WAREHOUSE_ID` |
| `TOO_LARGE_FOR_TASK` | A forecasting table is over the row limit | Survey a shorter time window, or name the series with `groups` |

Error messages never repeat what the workspace answered, because that text can hold a host name
or a credential.

## Optional: a Genie Agent for business users

A Genie Agent (formerly a Genie space) answers questions in plain language over tables. Point one
at `main.surveyor.surveyor_runs` and `main.surveyor.surveyor_checks`, and people who never open a
notebook can ask "which tables got a NO-GO this month?" or "what is the most common blocking
problem?". Add a short instruction to the Genie Agent: "One row of `surveyor_runs` is one survey.
The latest survey of a table is the row with the newest `generated_at` for its `source_ref`."
