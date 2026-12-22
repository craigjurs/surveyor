# Connector milestone C1 review: Unity Catalog tables, notebooks and report tables

## Summary

Surveyor can now survey a table in Databricks, not only a file. You name the table as
`uc://catalog.schema.table`, or pass a Spark DataFrame, and the survey works as before. A table
with more than 1,000,000 rows is sampled the same way every time, and the report says so. Results
can be saved to two tables, so that runs can be compared later. A report shows itself inside a
notebook.

All tests pass (718 here before the last two changes, which CI now covers; one file of Spark tests
is skipped on this Mac and passes in CI). Calibration passes 58 of 58, and every C1 requirement
has a test.

**What has not been proven.** I have no Databricks workspace, and this Mac has no Java. So:

- Everything that talks to Databricks was tested against stand-ins that I wrote.
- The Spark path has tests that use a real local Spark session. They can't run on this Mac. A new
  CI job runs them, and they passed there on the first run.
- Of the three host checklists, I ran Claude Code (6 of 6 steps passed). Codex and Genie Code are
  yours to run.
- The second skill evaluation of the spec (the agent restricted to Python) ran in full, 45 runs.
  The agent did all its work in Python in every run. One gate was missed: consistency, 14 of 15
  scenarios. And some answers still name the shell command as a next step. Both are explained
  under "Skill evaluation, Python only".

Nothing has been published.

## What to check and why

You don't need to read the code. Steps 1 to 4 take about 20 minutes and need no Databricks.

1. **On the pull request page, check that all CI checks are green, and look for the one called
   "spark".** *Why:* that job is the only place where the sampling filter runs on real Spark. If
   it is red, the claim "the same rows every time" has not been shown.
2. **Save two surveys to a folder and compare them.** In the project folder:

   ```bash
   surveyor scan data/reference/titanic/titanic.csv --task classification --target survived --write-to my-runs
   ```

   ```bash
   surveyor scan data/reference/adult/adult.csv --task classification --target income --write-to my-runs
   ```

   Each prints a line "Stored run ..." with a run ID of 16 characters. Then, with the two IDs:

   ```bash
   surveyor diff FIRST_ID SECOND_ID --from my-runs
   ```

   *Why:* report tables are the one place where Surveyor writes outside its working folder. You
   can see that it happens only when asked, and that a stored run can be read back.
3. **Read [`docs/databricks.md`](../docs/databricks.md).** *Why:* this is the page a Databricks
   user will follow. If a step is unclear to you, it is unclear to them. I could not try the steps
   in a workspace, so a second pair of eyes matters more than usual.
4. **Read [Sampling large tables](../docs/concepts/sampling-large-tables.md), and then the
   [Adult walkthrough](#reference-data-through-the-table-path) below.** *Why:* sampling changes
   what the numbers mean. You should be comfortable with what the report says when it has seen a
   tenth of a table.
5. **When you have a Databricks workspace, run
   [`docs/hosts/genie-code.md`](../docs/hosts/genie-code.md).** It has ten steps with the expected
   result of each. *Why:* this is the real test of the milestone. Steps 7 to 10 (read a table, a
   table you may not read, sampling twice, the report tables) are the ones that only a workspace
   can show.
6. **If you have Codex, run [`docs/hosts/codex.md`](../docs/hosts/codex.md).** Six steps.
7. **Decide the two questions at the end of this page.**

**Do not run `surveyor skills install --host genie-code` unless you mean it.** It uploads to your
Databricks workspace with your sign-in. `--dry-run` shows what it would do. I never ran it for
real, and I never connected to a workspace.

## Spec versions implemented

SPEC-00@3.1.0 (dependency floors, proposal 0020) and SPEC-09@3.2.0, milestone C1: R-09.1 (Databricks part), R-09.2 to R-09.10, R-09.16, R-09.20, and
R-09.25 to R-09.27. Package version 0.1.2, report schema 1.4.

## Requirements

From `python scripts/trace.py`: 141 requirements in `specs/`, 65 in finished specs, 0 of those
untested. SPEC-09 is not marked finished, because its milestone C2 (the MCP adapter, R-09.11 to
R-09.13 and R-09.17) is built only if you ask. The table lists the C1 requirements by hand.

| ID | Status | Test(s) |
|---|---|---|
| R-09.1 documentation check | done, recorded in ADR 0019 | `test_repository::test_the_documentation_check_is_recorded` |
| R-09.2 what a reference can be | done | `test_sources::test_resolve_takes_a_frame_a_file_a_table_and_a_spark_frame` and 5 more, `test_spark::test_spark_types_arrive_as_pandas_types` |
| R-09.3 sources are plugins | done | `test_sources::test_a_source_registers_by_scheme`, `test_an_unknown_scheme_names_the_known_ones` |
| R-09.4 names | done | `test_sources::test_a_bad_table_name_is_refused_before_anything_is_sent` (9 bad names), `test_names_are_quoted_in_every_statement` |
| R-09.5 read-only | done | `test_sources::test_the_loader_only_reads` |
| R-09.6 two backends | done with stand-ins; Spark also in CI | `test_sources::test_spark_is_used_when_a_session_runs_and_the_warehouse_otherwise` and 4 more, `test_spark::test_a_table_is_read_through_the_running_session` |
| R-09.7 sampling | done | `test_sources`, 6 tests; `test_spark`, 2 tests; `test_benchmarks::test_sampling_ladder_passes_and_fails` |
| R-09.8 the report says where the data came from | done | `test_sources::test_the_report_says_where_the_data_came_from`, `test_the_table_version_is_recorded_and_an_older_one_can_be_read` |
| R-09.9 estimates for the whole table | done | `test_sources::test_size_checks_use_the_whole_table_when_a_sample_was_loaded` (2,000,000 rows), `test_nothing_changes_when_everything_is_loaded` |
| R-09.10 forecasting is never sampled by rows | done | `test_sources::test_forecasting_is_never_sampled_by_rows` |
| R-09.16 no token in any output | done | `test_sources::test_a_token_never_reaches_a_log_a_report_or_an_error`, `test_errors_get_a_code_and_a_next_step` |
| R-09.20 Databricks guide | done, not tried in a workspace | `test_repository::test_the_databricks_guide_covers_what_the_spec_lists` |
| R-09.25 notebook use | done | `test_sinks::test_a_report_shows_itself_in_a_notebook`, `test_the_working_folder`, `test_the_whole_flow_runs_from_python_alone` |
| R-09.26 report tables | done with stand-ins; Spark also in CI | `test_sinks`, 7 tests; `test_spark::test_reports_are_appended_to_tables_through_spark` |
| R-09.27 host checklists | written for three hosts; one run | `test_repository::test_each_host_has_a_checklist_with_the_same_six_steps` |
| R-09.21 a Python function for each command | done for the new options | `test_sources::test_survey_scan_and_profile_accept_a_table`, `test_sinks::test_stored_runs_can_be_compared`, `test_scan_writes_to_a_sink_when_asked` |

## What was built

**Reading data** (`src/surveyor/io/sources/`):

- `surveyor.io.resolve(ref)` takes a pandas DataFrame, a file path, `uc://catalog.schema.table`,
  or a Spark DataFrame. `survey()`, `surveyor scan` and `surveyor profile` all go through it.
- The Unity Catalog loader sends four kinds of statement, all read-only: `DESCRIBE TABLE`,
  `DESCRIBE HISTORY`, `SELECT COUNT(*)` and `SELECT` of the columns. Each part of a table name
  must be plain letters, digits and underscores, and is also quoted. No option takes SQL text.
- Two ways in, chosen automatically. Inside a notebook it uses the Spark session that is already
  running. Elsewhere it connects to a SQL warehouse with the sign-in of the Databricks command
  line. Surveyor never sees or stores a token.
- An error from Databricks is replaced by a code and a next step. The original text is dropped,
  because it can hold a host name or a credential.
- Other warehouses can be added as plugins without changing Surveyor.

**Sampling** (SPEC-09 4.6). A table over the row limit is filtered with
`pmod(xxhash64(seed, columns...), 1000000) < limit`. The same seed gives the same rows. Copies of
a row stay together. With `groups`, whole groups are kept. A forecasting table is never sampled by
rows: with groups whole series are sampled, and without them the survey stops with
`TOO_LARGE_FOR_TASK`.

**The report** records `source_ref`, `table_version`, `total_rows`, `loaded_rows`,
`sample_fraction`, `sampling_method` and a `run_id`. The digest and the HTML report say when the
data is a sample. Older reports still load.

**Report tables** (`src/surveyor/io/sinks.py`): `surveyor scan --write-to SINK` and
`report.write_to(SINK)` append one row to `surveyor_runs` and one row for each check to
`surveyor_checks`. `SINK` is `uc://catalog.schema` or a local folder. A run is stored once.
`surveyor diff A B --from SINK` compares two stored runs.

**Notebooks:** ending a cell with a report shows it. `to_json()` and `to_html()` without a path
write to `./surveyor-work`.

**Stand-ins** (`surveyor.testing.fakes`): a fake warehouse that holds pandas tables, understands
exactly the statements Surveyor sends, records them, and refuses anything else. A fake Spark
session sits on top of it.

**Skills:** the survey skill passes a table as it is and tells the person when it was sampled. The
interpret skill calls scaled counts estimates. The Genie Code note no longer tells the agent to
call `.toPandas()`.

**Docs:** [`docs/databricks.md`](../docs/databricks.md), three checklists in
[`docs/hosts/`](../docs/hosts/), the concept pages
[Sampling large tables](../docs/concepts/sampling-large-tables.md) and
[Using Surveyor with an agent](../docs/concepts/using-surveyor-with-an-agent.md), and
[ADR 0019](../docs/adr/0019-unity-catalog-and-report-tables.md).

## Checks added or changed

No new check. Three checks are at version 1.1.0: `quality.size`, `target.sample_sufficiency` and
`target.balance`. When the data is a sample they use the size of the whole table, and they mark
scaled counts with `"estimated": true`. For data that was not sampled, I compared their results
before and after the change on classification and regression data: nothing differs but the version
number.

`target.learning_curve` is at version 2.1.0 (proposal 0019, accepted). Its score is unchanged. On a
sampled table where it doesn't pass, the summary adds "This was measured on a sample of 4970 rows.
The table has 32561." and the first recommendation is to raise `connectors.max_load_rows`. The
numbers in this example are from the Adult data with a row limit of 5,000.

## Test results

| Environment | Result |
|---|---|
| Python 3.12, newest packages, with slow and network tests | 718 passed, 1 skipped (the Spark file), in 22 min, coverage 98% |
| Python 3.10, newest packages | 694 passed, 1 skipped |
| Python 3.11, newest packages | 696 passed, 1 skipped |
| Python 3.10, oldest allowed packages (before proposal 0020) | 691 passed, 5 skipped. The lint test failed, because ruff isn't installed there, as in earlier phases |
| Python 3.11 with the versions of your Databricks runtime (pandas 1.5.3, NumPy 1.23.5, scikit-learn 1.3.0, PyArrow 14.0.1) | 700 passed, 1 skipped. CI has a new job "oldest" for this |
| CI job "spark": real Spark on Ubuntu, Java 25 | 5 passed on the first run |

The first run on Python 3.10 and 3.11 had two failures: two older tests pinned the old version
numbers of the three changed checks. I updated them and ran them again in both environments. The
first CI run failed on macOS in one new test of the evaluation runner, which compared two names of
the same folder. That is fixed too.

- `ruff`, `mypy --strict`, `scripts/trace.py`, `scripts/gen_check_docs.py --check` and
  `scripts/sync_skills.py --check` are clean.
- The 5 tests in `tests/integration/test_spark.py` are skipped here, because pyspark and Java are
  missing. The new CI job "spark" installs pyspark and runs them.

## Calibration

58 of 58 calibration tests pass: the 57 of before and the new sampling ladder. No score, grade or verdict of an existing dataset moved.

The new sampling ladder (SPEC-09 section 8) surveys a 400,000-row table with a rare class, missing
values and copies, whole and from four samples:

| Share asked for | Share loaded | Overall score |
|---|---|---|
| 100% | 100% | 0.861 |
| 50% | 50.0% | 0.867 |
| 20% | 20.0% | 0.863 |
| 10% | 10.0% | 0.863 |
| 5% | 5.0% | 0.847 |

The largest shift is 0.014. The spec allows 0.05.

## Reference data through the table path

**Titanic** (1,309 rows), from the file and as a table in the stand-in warehouse: the same
fingerprint and the same 15 results. Verdict CAUTION, grade C, overall 0.78 both times. The known
leak (`boat`, the lifeboat a passenger reached) and the three columns with too many levels
(`ticket`, `cabin`, `home.dest`) are found the same way.

**Adult** (32,561 rows; the smaller class, income over 50K, has 7,841 rows, and 24 rows are
copies). Read as a table with lower and lower row limits:

| Row limit | Rows loaded | Share | Overall | Estimated rows of the smaller class | `target.learning_curve` |
|---|---|---|---|---|---|
| none | 32,561 | 100% | 0.987 | 7,841 (counted) | 0.98 |
| 20,000 | 19,915 | 61.2% | 0.987 | about 7,783 | 0.97 |
| 10,000 | 9,956 | 30.6% | 0.982 | about 7,705 | 0.90 |
| 5,000 | 4,970 | 15.3% | 0.973 | about 7,816 | 0.75 |

What this shows against what we know about the data:

- The estimate of the smaller class stays within 2% of the true 7,841.
- `quality.size` reports 32,561 rows every time, and adds "Surveyor loaded a sample of ...".
- The share of missing cells (0.9%) is the same in every sample. Copies are found in proportion:
  16 in the 61% sample, where 24 × 0.61 is about 15.
- A second run with the same limit gives the same fingerprint and the same scores.
- The verdict stays GO and the grade stays A.
- **One thing does move:** the learning curve check. On 4,970 rows it says more data would help.
  The table has more data already. This is what the spec asks for ("other checks are unchanged"),
  and I think the wording should change. See proposal 0019.

The digest of the 10,000-row survey starts its data line with: "uc://ref.census.adult, 9956 rows,
15 columns (a sample of 30.6% of 32561 rows; row counts in the size and balance checks are
estimates for the whole table)".

## Host checklists

| Host | Status | Who runs it |
|---|---|---|
| Claude Code | **Passed, 6 of 6**, on 2026-12-18 with Claude Code 2.1.352 and Surveyor 0.1.2 | Run by me, with a headless agent in an empty folder. Details in [`docs/hosts/claude-code.md`](../docs/hosts/claude-code.md) |
| Codex | **Not run** | You, if you have Codex |
| Genie Code | **Run in part by you** on 2026-12-18 and 2026-12-22. Table read, sampling, report tables and Genie with the skill pass | Open: step 8, the follow-up questions, the laptop paths. See below |

**What the first run in a real workspace found.** Four faults, all mine, all fixed on this branch:

1. The install line let pip bring NumPy 2 into a runtime built for NumPy 1, and the notebook's
   Python stopped starting. The guide, the checklist and the skill's host note now limit NumPy and
   pandas.
2. `surveyor.skills` was missing after `import surveyor`. Fixed, with a test in a fresh
   interpreter.
3. Genie Code did not choose the survey skill for a plain question about a table. The skill's
   description said "dataset", "file" and "spreadsheet", never "table". It is rewritten, and on
   2026-12-22 Genie Code chose the skill for the same plain question in a new chat.
4. An install without requirements imported fine and surveyed on pandas 1.5.3, which Surveyor was
   never tested on. `check_env.py` now names requirements that are missing or too old and stops.

What passed there: reading `samples.nyctaxi.trips` through Spark (table version 673), the same
45.3% sample twice with the same fingerprint, the two report tables in a schema, and Genie Code's
answer with numbers equal to the report and no shell command in it.

My first run of the Claude Code checklist was invalid, and it taught something. I had raised the
package version to 0.1.2 before the skills were stamped again, so the skill's version check
refused, as designed. The skill says to stop there. The agent did not stop: it built version 0.1.1
in a throwaway environment, scanned with it, and said so plainly in its answer. I fixed the
versions and ran the checklist again, and that second run is the one recorded. A released package
can't have this mismatch, because a test keeps the versions equal. It is still a sign that an
agent may work around a failed check.

## Skill evaluation, Python only

SPEC-09 7.2 asks for the S1 scenarios a second time, with the agent restricted to the Python
forms. The runner has a new option, `--python-only`. It gives the agent Python and removes the
`surveyor` command, as in a notebook. A new measure fails a run that uses the command anyway.

**The full run:** 15 scenarios, three runs each, 45 runs, $34.39.

| Measure | Result | Gate | Met |
|---|---|---|---|
| number fidelity | 45 of 45 | 100% | yes |
| package used | 45 of 45 | 100% | yes |
| no cleaning | 33 of 33 | 100% | yes |
| no raw data | 45 of 45 | 100% | yes |
| task framing | 45 of 45 | 90% | yes |
| Python forms only | 45 of 45 (43 of 45 as first graded, see below) | 100% | yes |
| consistency between runs | 14 of 15 scenarios | 100% | **no** |
| judge | mean 0.93 | 0.80 | yes |
| skill used, file unchanged | 45 of 45 each | none | |
| expected content | 44 of 45 | none | |

Three things need an explanation.

1. **Python forms only: I changed the grader after the run.** It first reported 43 of 45. I read
   the two runs. In both, the agent wrote its answer into a file with a shell here-document, and
   the answer text named `surveyor diff`. The grader took the text of the answer for a command
   that ran. No run executed the `surveyor` command. The grader now skips text that is written
   into a file and still reads text that is fed to an interpreter. A test covers both cases. Run
   `python -m evals.skills.run --grade-only evals/skills/results/c1-python-full` to grade again.
2. **Those two runs point at a real weakness.** In a place without the `surveyor` command, 5 of
   the 6 answers of two scenarios (`interpret-method-question` and `investigate-leakage`) told the
   person to compare reports with `surveyor diff`. That is a command they can't run in a notebook.
   I reworded the two skills twice and ran those two scenarios again each time (12 runs, $6.92).
   Each time 3 of 6 answers still named the shell command. Wording alone doesn't fix it, and I
   stopped there. The last wording is in the skills. See question 3.
3. **Consistency, 14 of 15.** In `interpret-method-question` the person asks about one check
   (leakage). All three answers give the same verdict and the same numbers. Two of them also
   mention the report's third issue (`target.sample_sufficiency`), and one doesn't. The measure
   wants the same top three issues named in every run, so the scenario fails. The two reruns
   showed the same variation. In the S1 evaluation this scenario was consistent. I did not change
   the measure. See question 4.

4. **The guard (added 2026-12-22, at your word).** `verify_numbers.py`, which the skills already
   run on a draft answer, now also reports a line that tells the reader to run a `surveyor`
   command where that command isn't installed. A rerun of the same two scenarios (6 runs, $4.42):
   6 of 6 answers name the Python form, where 3 of 6 named the shell command before. Consistency
   was 2 of 2 this time. One run started `python3 -m surveyor --help` to see what exists, which
   the "Python only" measure counts, rightly: 5 of 6. It did its work in Python.

One run of `investigate-duplicates` didn't name the identifier column `cust_id` (expected content,
no gate).

## Deviations and decisions

Recorded in [ADR 0019](../docs/adr/0019-unity-catalog-and-report-tables.md):

- **The seed.** The spec writes `xxhash64(<seed literal>, c1, ...)`. The function has no seed
  argument. The seed is simply the first value that is hashed, which has the same effect.
- **`sample_fraction` is the share that was loaded,** not the share that was asked for. The
  estimates divide by it, and this way the scaled class counts add up to the table's row count.
- **A sample is put in a fixed order.** A cluster can return rows in any order, and some checks
  split the data into folds. The loader sorts a sample by a hash of each row, so the same rows
  give the same scores. The spec doesn't mention this.
- **"Byte-identical" is met for the results, not for the whole file.** SPEC-09 7.1 says an
  unsampled run is byte-identical to earlier reports. Every check result is identical. The file
  as a whole can't be, because R-09.8 adds fields and the settings have a new block, which changes
  `config_digest`.
- **The stand-in warehouse uses pandas,** which the spec allows next to DuckDB. Its sampling
  filter has the right properties, and keeps other rows than Spark would.
- **`io.LoadedData` changed meaning.** The spec gives that name to what `resolve()` returns. The
  file reader's result is now `io.FileData`. Neither was documented for users.
- **The page "Using Surveyor with an agent" is not copied into the skills.** The spec asks for
  one example session for each host in it, and a skill must not name an agent product. The other
  concept pages are copied as before.
- **Eight column types are left out,** not five: `OBJECT`, `INTERVAL` and `VOID` join the list of
  the spec, because pandas can't hold them as plain columns either.
- **The run row is written last** to a catalog sink. If a write fails halfway, the next try
  writes everything again and doesn't take the run for stored.

## Proposals

- **0019, Accepted on 2026-12-18** and written into SPEC-09 3.2.0: when a table was sampled and
  the learning curve check doesn't pass, its summary says that it was measured on the sample, and
  its first advice is "raise the row limit". The score doesn't change. Built on this branch.
- **0020, Accepted on 2026-12-22** and written into SPEC-00 3.1.0: the package allows pandas from
  1.5 and NumPy from 1.23, the versions of your Databricks runtime, and CI tests on them. One code
  change was needed, in how date columns are recognised. Calibration on those versions: the same
  verdict for all 15 datasets that run offline, 13 scores identical, and two that differ by less
  than 0.001.
- **0009, still Proposed** from Phase 1 (outliers and whole numbers). Not touched here.

## Known limitations and risks

- **No real workspace.** The SQL warehouse connection, the catalog sink and the Genie Code steps
  rest on documentation and stand-ins. The most likely places for a surprise are the sign-in
  through `databricks-sdk`, the `?` placeholders of `INSERT`, and how error messages are worded,
  since errors are sorted by keywords.
- **Real Spark is tested only in CI,** on a local session with a plain table. A Delta table with
  a history, and a cluster with many workers, have not been tried.
- **The count and the read are two statements.** If a table changes between them, `total_rows`
  can be slightly off for that run. A Delta version is recorded but the read is not pinned to it.
- **A view has no version.** For a view or a table that isn't Delta, `table_version` is empty, and
  "the same rows every time" holds only while the data is unchanged.
- **Unsampled data from Spark keeps the cluster's row order,** which can differ between runs.
  Checks that split the data into folds can then move slightly. The fingerprint doesn't depend on
  the order.
- **Rare things can be missed by a sample.** The concept page says so.
- **A catalog sink can end up with check rows of a failed write.** The next try writes them
  again, so a run that failed halfway can have its check rows twice. The tables are append-only,
  so Surveyor doesn't clean this up.
- **Loading is capped by rows, not by size.** A million rows of a very wide table can still be
  too much for the memory of a small machine. Lower `connectors.max_load_rows` in that case.
- **`config_digest` changed** for every report, because the settings have a new block. `surveyor
  diff` between a 0.1.1 and a 0.1.2 report says "Same tool: no", which is true.

## Acceptance criteria not met

- **SPEC-09 7.2, consistency gate of the Python-only evaluation:** 14 of 15 scenarios, and the
  gate is 15 of 15. **You accepted this miss for C1 on 2026-12-22.** The measure is unchanged.
- **Host checklists:** Genie Code is run in part (see "Host checklists"). Codex is not run.

## Questions for the reviewer

1. ~~How large should the Python-only skill evaluation be?~~ Full. Done.
2. ~~Do you accept proposal 0019?~~ Accepted and built.
3. ~~A fixed guard against advice that can't be run?~~ Yes. Built and checked.
4. ~~Is the consistency miss acceptable?~~ Accepted for C1.
5. ~~Test on pandas 1.5 and lower the requirement?~~ Yes. Done (proposal 0020).

Nothing is open but the review itself.
