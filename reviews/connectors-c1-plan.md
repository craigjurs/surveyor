# Connector milestone C1: plan

Spec: SPEC-09 3.1.1 (everything except the MCP adapter, which is C2 and waits for the owner).
Branch `connectors-c1`. Package version 0.1.2. Report schema 1.4.

## Order of work

1. **Platform facts (R-09.1).** Read the current documentation of the Databricks SQL connector,
   `xxhash64`, `pmod`, `DESCRIBE HISTORY` and Genie Code skills. Record them in ADR 0019 and choose
   the pins of the `databricks` extra.
2. **Data references (R-09.2, R-09.3).** `surveyor/io.py` becomes the package `surveyor/io/`
   (4.9). `surveyor.io.resolve(ref)` takes a pandas DataFrame, a file path, `uc://a.b.c` or a
   Spark DataFrame. Sources register by scheme in the entry point group `surveyor.sources`.
   `survey()`, `profile_data()`, `surveyor scan` and `surveyor profile` all go through it.
3. **Unity Catalog loader (R-09.4 to R-09.7, R-09.10, R-09.16).** Name check and backticks, three
   statement shapes only (`SELECT`, `DESCRIBE`, `SHOW`), a Spark backend and a SQL warehouse
   backend, type mapping, table version, hash sampling by rows or by groups.
4. **Where the data came from (R-09.8, R-09.9).** New fields in `report.dataset`, `report.run_id`,
   and population estimates in `quality.size`, `target.sample_sufficiency` and `target.balance`
   (one MINOR version each).
5. **Report tables (R-09.26).** `report.write_to(sink)`, `surveyor scan --write-to`, a local
   Parquet sink and a `uc://catalog.schema` sink, and `surveyor diff A B --from SINK`.
6. **Notebook use (R-09.25).** `Report._repr_html_`, the working folder, and report writers that
   need no path.
7. **Tests (7.1).** Fakes for the SQL connection and for Spark in `surveyor.testing.fakes`, a pure
   Python reference of the hash filter, the token leak test, parity tests for every new option.
   A CI job runs the Spark path on real local Spark.
8. **Calibration (8).** One ladder: sample fraction 1.0 to 0.05 on 400,000 rows.
9. **Docs.** `docs/databricks.md`, `docs/hosts/*.md`, the two concept docs, README, CHANGELOG.
10. **Skills.** The survey skill names table references and says what to tell the person when a
    table was sampled. The digest shows the sampling line.
11. **Evaluation (7.2).** The S1 scenarios once more with the agent restricted to the Python forms.
12. **Host checklist** for the host I run in. Review packet and pull request.

## Spec questions found while planning

- **`xxhash64` has no seed argument in SQL.** 4.6 writes `xxhash64(<seed literal>, c1, ..., ck)`,
  which is valid: the seed is the first value that is hashed. No change needed.
- **Two things are called `LoadedData`.** `surveyor.io.read()` has returned a `LoadedData` for
  files since Phase 1, and 4.5 gives that name to the result of a source. The file result becomes
  `FileData`. It was not part of the documented interface.
- **`sample_fraction`.** 4.6 defines `f = M / N` as the fraction asked for. The report records
  the fraction that was loaded, `loaded_rows / total_rows`, because the population estimates of
  4.6.4 need the real one. Recorded in the ADR.
- **No Databricks workspace and no Java here.** Everything about Databricks is tested with fakes.
  The Spark path is also tested on real local Spark in CI. The SQL warehouse path, the Unity
  Catalog sink and the Genie Code checklist stay unverified until the owner runs them.
