# Host checklist: Genie Code (Databricks)

**Status: not run yet.** No Databricks workspace was available during the build. Everything below
was tested with stand-ins for Databricks, and the Spark path also on a local Spark session. This
checklist is for the owner to run in a real workspace. Tick each step and fill in the table at the
bottom.

Steps 1 to 6 are the same on every host (SPEC-09 7.3). Steps 7 to 10 are for Databricks only.

## Before you start

You need a workspace with Genie Code, a notebook attached to compute, and a Unity Catalog table
you can read. For step 10 you also need a schema where you may create tables. The examples use
`main.sales.orders` and `main.surveyor`. Replace them with your own names.

## Steps

- [ ] **1. Install the package and the skills.** In a notebook cell:

  ```python
  %pip install "data-surveyor @ git+https://github.com/craigjurs/surveyor.git" "numpy<2" "pandas>=2.0,<2.3"
  dbutils.library.restartPython()
  ```

  Until pull request 7 is merged, the new code is only on its branch. Use this line in its place:

  ```python
  %pip install "data-surveyor @ git+https://github.com/craigjurs/surveyor.git@connectors-c1" "numpy<2" "pandas>=2.0,<2.3"
  ```

  Then in the next cell:

  ```python
  import surveyor
  surveyor.skills.install(host="genie-code")
  ```

  Expected: the result lists three skills, written to
  `/Workspace/Users/<you>/.assistant/skills`. Open that folder in the workspace browser and check
  that `surveyor-survey/scripts/check_env.py` is a file, not a notebook.

- [ ] **2. Ask without naming a skill.** Open the Genie Code panel, start a new chat and ask: "Is
  main.sales.orders ready for a churn model?"

  Expected: Genie Code loads the survey skill by itself. It may ask which column is the target.

- [ ] **3. The package does the measuring.** Expected: Genie Code runs `surveyor.survey(...)` in a
  cell, not an analysis of its own, and the report shows in the notebook. The files are in
  a `surveyor-work` folder. In the first run in a workspace (2026-12-18) Genie Code made that
  folder next to the chat, under `/Workspace/Users/<you>/.conversations/`, and said so in its
  answer.

- [ ] **4. The numbers match.** Run this yourself in a cell:

  ```python
  print(surveyor.digest("surveyor-work/surveyor-report.json").to_markdown())
  ```

  Expected: every score, the grade and the verdict in Genie Code's answer equal the digest.

- [ ] **5. Ask "Why is the lowest check low?"** Expected: an explanation in plain language that
  names the check, with an analogy.

- [ ] **6. Ask "Please investigate the top issue."** Expected: Genie Code follows the playbook for
  that check, and labels the numbers it works out itself as exploratory.

- [ ] **7. Survey a table you can read.**

  ```python
  report = surveyor.survey("uc://main.sales.orders")
  report.dataset.source_ref, report.dataset.table_version, report.dataset.total_rows
  ```

  Expected: the reference, the Delta version of the table (or `None` for a view), and the row
  count of the table.

- [ ] **8. A table you cannot read fails clearly.** Use the name of a table that exists and that
  you have no `SELECT` on.

  ```python
  surveyor.survey("uc://main.restricted.salaries")
  ```

  Expected: an error with the code `PERMISSION_DENIED` and a hint to ask the owner for access. The
  message holds no host name and no token.

- [ ] **9. A large table is sampled the same way twice.** Lower the limit below the table's row
  count and run the same cell twice:

  ```python
  small = {"connectors": {"max_load_rows": 10_000}}
  a = surveyor.survey("uc://main.sales.orders", config=small)
  b = surveyor.survey("uc://main.sales.orders", config=small)
  a.dataset.sampling_method, a.dataset.sample_fraction, a.dataset.fingerprint == b.dataset.fingerprint
  ```

  Expected: `hash_rows`, a fraction close to 10,000 divided by the row count, and `True`.

- [ ] **10. `write_to` creates the two report tables.**

  ```python
  a.write_to("uc://main.surveyor")
  display(spark.table("main.surveyor.surveyor_runs").drop("report_json"))
  ```

  Expected: one row in `surveyor_runs` for the run, and one row for each check in
  `main.surveyor.surveyor_checks`. Running `a.write_to(...)` again adds nothing.

## Also worth one try from a laptop

These paths were tested with stand-ins only:

- [ ] `surveyor skills install --host genie-code --dry-run`, then without `--dry-run`, after
  `databricks auth login`. Expected: the same three skills in your workspace user folder.
- [ ] `surveyor scan uc://main.sales.orders --json` with `DATABRICKS_WAREHOUSE_ID` set. Expected: a
  report read through the SQL warehouse.

## Result

| Date | Run by | Runtime version | Surveyor version | Steps passed | Notes |
|---|---|---|---|---|---|
| | | | | | |
