# Notes for Genie Code in a Databricks notebook

Use these notes when you run inside a Databricks notebook and have no terminal.

- **Run Python, not shell commands.** Every step in the skill shows a `Python:` form. Use that form
  in a notebook cell. Call `.model_dump(mode="json")` on a result when you need plain data.
- **Install the package in a cell**, then restart Python so the notebook sees it:

  ```python
  %pip install data-surveyor
  dbutils.library.restartPython()
  ```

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
- **Data.** Read files from a workspace folder or a volume by path. Convert a Spark DataFrame with
  `.toPandas()` before you pass it to `surveyor.survey`, and write that step in `prep_log.md` as a
  format conversion. Do not filter or sample rows yourself.
