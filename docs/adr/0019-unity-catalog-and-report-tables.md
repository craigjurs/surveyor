# ADR-0019: Unity Catalog loader, sampling and report tables

**Status:** Accepted
**Date:** 2026-12-18

## Context

R-09.1 asks for a check of the current documentation before the loader is written, and for a
record of what was found. Milestone C1 also left several choices to the build. No Databricks
workspace was available during the build, and the build machine has no Java.

## What the documentation says

Read on 2026-12-18.

| Subject | Source | What it says |
|---|---|---|
| SQL connector | pypi.org/project/databricks-sql-connector, docs.databricks.com/aws/en/dev-tools/python-sql-connector | Latest version 4.11.0, Python 3.10 and later. Since 4.0 PyArrow is an extra, `[pyarrow]`. A cursor has `fetchall_arrow()`. Sign-in through `credentials_provider` with `databricks.sdk.core.Config` |
| `xxhash64` | docs.databricks.com/aws/en/sql/language-manual/functions/xxhash64 | `xxhash64(expr1 [, ...])` returns a BIGINT. It has no seed argument |
| `pmod` | SQL language manual | `pmod(dividend, divisor)` is never negative for a positive divisor |
| Table history | docs.databricks.com/aws/en/delta/history | `DESCRIBE HISTORY table LIMIT 1` returns the newest version in the column `version` |
| Genie Code skills | docs.databricks.com/aws/en/genie-code/skills | Skills load from `/Workspace/.assistant/skills` and `/Users/{user}/.assistant/skills`. A user can register another folder in settings. A Git folder is not loaded by itself, and Unity Catalog is not named as a place for skills |

## Decisions

- **The seed is the first hashed value.** SPEC-09 4.6 writes `xxhash64(<seed literal>, c1, ...)`.
  The function has no seed argument, and it doesn't need one: a literal as the first value changes
  every hash, which is what a seed is for.
- **Pins.** `databricks-sql-connector[pyarrow]>=4.0,<5` and `databricks-sdk>=0.30`. The loader
  reads Arrow results and falls back to plain rows when PyArrow is missing.
- **`sample_fraction` is what was loaded.** It is `loaded_rows / total_rows`, not the fraction
  that was asked for. The estimates of R-09.9 divide by it, and with the true fraction the scaled
  class counts add up to the table's row count.
- **Three checks estimate, and say so.** `quality.size`, `target.sample_sufficiency` and
  `target.balance` are at version 1.1.0. Their evidence carries `estimated: true` or
  `loaded_rows` only when the data is a sample, so a report of unsampled data has the same results
  as before.
- **`io.LoadedData` is now what `resolve()` returns.** SPEC-09 4.5 gives that name to the pair of
  frame and source information. The class that the file reader returned under that name is now
  `io.FileData`.
- **Errors from Databricks are translated, never repeated.** The original message can hold a host
  name, a path or a credential. The loader maps it to a code and a hint by keywords
  (`PERMISSION_DENIED`, `INPUT_NOT_FOUND`, `INPUT_UNREADABLE`) and drops the text.
- **The table version is best effort.** If `DESCRIBE HISTORY` fails for any reason (a view, a
  table that isn't Delta, no right to read the history), `table_version` is null and the survey
  goes on.
- **Complex and binary columns are left out by their declared type.** The list is `ARRAY`, `MAP`,
  `STRUCT`, `VARIANT`, `BINARY`, `OBJECT`, `INTERVAL` and `VOID`: the five of the spec, and three
  more that pandas can't hold as a plain column.
- **A local sink is one Parquet file for each run** in `surveyor_runs/` and `surveyor_checks/`.
  Appending never rewrites a file, and pandas reads each folder as one table.
- **A run is stored once.** `write_to` looks for the `run_id` first and writes nothing if it is
  there. The result says `already_stored`.
- **The catalog sink writes with two kinds of statement** on the SQL backend: `CREATE TABLE IF NOT
  EXISTS` and `INSERT INTO ... VALUES` with parameters. The loader's read-only rule (R-09.5) is
  about loading and is tested on the loader alone.
- **A sample is put in a fixed order.** A cluster can return the rows of a sample in another
  order on another run. The loader sorts a sample by a hash of each row, so the same rows give
  the same scores. Unsampled data is left in the order in which it arrives.
- **A Spark session is found, never started.** Surveyor uses `SparkSession.getActiveSession()`,
  and imports pyspark only if it is already imported or the process runs inside Databricks.
- **The stand-ins don't copy Spark's hash.** `surveyor.testing.fakes` keeps rows with a hash of
  its own. It has the same properties (fixed for a seed, equal rows together, the right fraction)
  and other rows than a real warehouse would keep. A CI job runs the real filter on a local Spark
  session.

## Consequences

- The SQL warehouse backend, the catalog sink and the upload to Genie Code have not run against a
  real workspace. `docs/hosts/genie-code.md` lists the steps that are open.
- Unsampled data from Spark keeps the order in which the cluster returns it. That order can
  differ between runs, and checks that split the data into folds can then move a little. The
  fingerprint is a sum over rows and does not depend on the order.
- The new `connectors` block is part of the configuration, so the `config_digest` of every report
  differs from the one that version 0.1.1 wrote for the same settings.
