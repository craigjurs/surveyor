# Notes for Genie Code in a Databricks notebook

Use these notes when you run inside a Databricks notebook and have no terminal.

- **Run Python, not shell commands.** Every step in the skill shows a `Python:` form. Use that form
  in a notebook cell. Call `.model_dump(mode="json")` on a result when you need plain data.
- **Install the package in a cell**, then restart Python so the notebook sees it:

  ```python
  %pip install data-surveyor "numpy<2" "pandas>=2.0,<2.3"
  dbutils.library.restartPython()
  ```

  Keep the two version limits: without them the notebook's Python can stop starting. The install
  lasts for the notebook's session. If `import surveyor` fails, run this cell again.

- **Run a script from the skill as a function.** Add the skill's `scripts` folder to the path, then
  import it:

  ```python
  import sys
  sys.path.insert(0, "<the skill folder>/scripts")
  from check_env import check_env
  check_env()
  ```

- **The working folder** is `./surveyor-work` next to the notebook, unless `SURVEYOR_WORK_DIR` is
  set. Write copies, logs and reports there.
- **Show the report** by ending a cell with the report object, or give the user the path of the
  HTML file in the working folder.
- **Data.** Name a Unity Catalog table as `"uc://catalog.schema.table"`, or pass a Spark DataFrame
  as it is: `surveyor.survey("uc://main.sales.orders", task=..., target=...)`. Do not call
  `.toPandas()`, and do not filter or sample rows yourself. The package samples a table that is too
  large, the same way every time, and records it. Read files from a workspace folder or a volume by
  path.
- **Permissions.** The table is read as the person who runs the notebook. If the error code is
  `PERMISSION_DENIED`, give them the hint. Do not look for another way to the data.
- **Report tables.** `report.write_to("uc://catalog.schema")` appends the result to two tables.
  Do it only when the person asks.
