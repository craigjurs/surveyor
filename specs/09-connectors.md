---
spec_id: SPEC-09
title: Agent hosts and data connections
version: 3.2.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2, SPEC-07@^2.1]
last_updated: 2026-12-18
---

# SPEC-09 Agent hosts and data connections

Rewritten by proposal 0003 (replaces 1.0.0, which centred on an MCP server hosted as a
Databricks App). Requirement IDs from 1.0.0 are kept where the requirement survives and marked
withdrawn where it does not.

## 1. Purpose

Make Surveyor work with **any agent that can run code and read skills**, without building
anything specific to one vendor, and let it read governed tables where they live.

The picture: Surveyor is a lab instrument and the skills are its operating manual. Any trained
technician can walk up, read the manual and use the instrument. Genie Code in a Databricks
notebook, Claude Code on a laptop and Codex in a terminal are three technicians. The instrument
and the manual are the same for all of them. Only the shelf where each one keeps the manual
differs.

## 2. Scope

**In scope:**
- A host-neutral contract: the package (CLI and Python API) is the only tool surface; skills
  follow the open Agent Skills format and contain nothing tied to one agent product.
- An installer that puts the skills where a given host looks for them.
- Notebook use, where there may be no terminal.
- Unity Catalog table access with deterministic sampling.
- Writing reports into tables, so results persist and can be queried.
- An optional MCP adapter over stdio (milestone C2, built only if the owner asks).

**Out of scope:** any always-on service; hosting an MCP server over HTTP; Databricks Apps;
Unity Catalog functions as tools; any language model call inside the package.

## 3. Requirements

### Platform facts must be re-checked

- **R-09.1** Before implementing host adapters (4.3), the Unity Catalog loader (4.5) or the MCP
  adapter (4.8), the build agent reads the current documentation for each host's skill
  locations and format, the Databricks SQL connector, and the MCP Python SDK, and records
  versions and differences in `docs/adr/`. Where a platform has changed, the agent follows the
  platform and raises a proposal for the spec text.

### Host-neutral contract (delivered in milestone S1)

- **R-09.21** Every CLI command has a Python function that returns the same content:
  `surveyor.profile_data()`, `surveyor.survey()`, `surveyor.digest()`, `surveyor.diff()`,
  `surveyor.tasks()`, `surveyor.list_checks()`, `surveyor.explain()`, `surveyor.version_info()`.
  Each returns a pydantic model whose `model_dump(mode="json")` equals the CLI's `--json`
  output for the same inputs. A parity test covers every pair.
- **R-09.22** Skills are host-neutral (4.2). A lint test enforces the rules.
- **R-09.23** The skills ship inside the wheel as package data (`surveyor/_skills/`, built from
  the single source `skills/` with hatch `force-include`). `surveyor skills list`,
  `surveyor skills path` and `surveyor skills install` (4.3) work from an installed package with
  no repository checkout. The Python equivalents are `surveyor.skills.install(...)` and
  friends, for notebooks.
- **R-09.24** Host locations are data, not code: `surveyor/_hosts.toml` (4.3). Adding a host
  means adding an entry. `--dest PATH` installs to any folder, so an unlisted host still works.
  `--profile`, `--dry-run` and `--yes` apply to hosts that are reached over the network.
- **R-09.29** `surveyor skills install --host genie-code` gives the same folder contents whether
  it runs in a Databricks notebook or on a laptop. Tested with a fake workspace client: file names
  and contents, refusal to overwrite, `--dry-run`, missing sign-in, no permission.
- **R-09.28** For hosts that do not load skills, `surveyor skills instructions` prints one
  instruction file (the number rule, "survey the data as it is", the workflow, the task mapping
  table, the answer shape, and where the concept docs and playbooks are) for pasting into that
  host's instruction file, such as `AGENTS.md`. It is generated from the skills; a test fails if
  the committed copy `deploy/agent_instructions.md` is stale. (Replaces R-09.19.)

### Notebook use (milestone C1)

- **R-09.25** Everything works in a notebook with no terminal: installing the skills, running a
  survey from a table name or a Spark DataFrame, and viewing the report. `Report` implements
  `_repr_html_` so a report displays inline. The working folder defaults to `./surveyor-work`
  and is overridden by `SURVEYOR_WORK_DIR`.

### Data references and Unity Catalog

- **R-09.2** `surveyor.io.resolve(ref)` accepts: a pandas `DataFrame`; a file path (SPEC-01); a
  reference `uc://<catalog>.<schema>.<table>`; and a Spark DataFrame (detected by duck typing,
  without importing pyspark at module import). `survey()`, `surveyor scan` and `surveyor
  profile` accept all of them.
- **R-09.3** Sources register through a `DataSource` protocol and the entry point group
  `surveyor.sources`, keyed by URI scheme, so other warehouses can be added without changing the
  core.
- **R-09.4** Each part of a `uc://` name must match `^[A-Za-z_][A-Za-z0-9_]*$` or be rejected
  with `INVALID_REFERENCE`. Names are also quoted with backticks in generated SQL. No parameter
  accepts free SQL text.
- **R-09.5** Loading is read-only: the loader issues only `SELECT`, `DESCRIBE` and `SHOW`
  statements. A test asserts this on every statement the loader can generate.
- **R-09.6** Two backends, chosen automatically: an active Spark session if one exists (the
  normal case in a Databricks notebook or job), otherwise a SQL warehouse through
  `databricks-sql-connector` (for an agent on a laptop that has Databricks credentials). The
  Spark backend needs no extra. The SQL backend needs the `databricks` extra.
- **R-09.7** Sampling follows 4.6 exactly and is deterministic: the same table version, seed and
  config give the same rows.
- **R-09.8** The report records where the data came from: `dataset.source_ref`,
  `table_version` (Delta version when available), `total_rows`, `loaded_rows`,
  `sample_fraction`, `sampling_method`. Additive; bumps the report schema minor version.
  (Changed in 2.0.0: `access_identity` removed; data is always read as the person running it.)
- **R-09.9** When data is sampled, checks that judge absolute size use population estimates
  (4.6.4). When data is not sampled, every result is identical to the behaviour in earlier
  specs.
- **R-09.10** Forecasting tasks are never row-sampled (4.6.3).
- **R-09.16** Tokens and credentials never appear in logs, reports or error messages. A test
  injects a marker token and searches all outputs for it.

### Report tables (milestone C1)

- **R-09.26** `surveyor scan ... --write-to <sink>` and `report.write_to(sink)` append the
  report to two tables (4.7). Sinks: `uc://<catalog>.<schema>` (Delta tables, through Spark or
  the SQL backend) and a local directory (Parquet files). Writing is append-only and creates the
  tables if missing. This is the only place Surveyor writes outside the working folder, and only
  when asked.

### Host acceptance (milestone C1)

- **R-09.27** Each supported host has an acceptance checklist in `docs/hosts/<host>.md` (7.3).
  The build agent runs the checklist for whichever host it is itself running in and reports the
  result. The others are run by the owner and recorded in the same file.
- **R-09.20** `docs/databricks.md` documents Surveyor in Databricks: install in a notebook,
  install the skills for Genie Code, survey a table, write report tables, and (optional) point a
  Genie Agent at the report tables for business users. (Changed in 2.0.0.)

### Optional MCP adapter (milestone C2, only on the owner's request)

- **R-09.11** `surveyor mcp serve` starts an MCP server over stdio. Needs the `mcp` extra.
  `import surveyor` never imports the MCP SDK. (Changed in 2.0.0: stdio only.)
- **R-09.12** Each MCP tool calls the same Python function as the matching CLI command
  (R-09.21), with a parity test.
- **R-09.13** No tool accepts or returns raw rows. The privacy property test from SPEC-00
  (R-00.23) is repeated on every tool result.
- **R-09.17** The server's `instructions` field carries the text from R-09.28.

### Withdrawn

- **R-09.14** (background scan jobs), **R-09.15** (HTTP access rules), **R-09.18** (Databricks
  Apps kit), **R-09.19** (replaced by R-09.28): withdrawn in 2.0.0.

## 4. Design

### 4.1 The contract with any agent host

A host can use Surveyor if it can do two things: **run a shell command or Python code**, and
**read instruction files**. Nothing else is assumed.

| Layer | What it is | Same on every host? |
|---|---|---|
| Instrument | `data-surveyor` package: CLI and Python API | Yes |
| Manual | Skills in Agent Skills format, plus concept docs and playbooks | Yes |
| Shelf | Where the host looks for skills, or its instruction file | No: one registry entry per host |

Hosts known at the time of writing: Claude Code, Codex, Genie Code (Databricks). Any future host
needs only a registry entry, or `--dest`.

### 4.2 Skill portability rules

These apply to every `SKILL.md` and reference file outside `references/hosts/`:

1. **Front matter** uses only `name` and `description`. `name` is lowercase letters, digits and
   hyphens and equals the folder name.
2. **No product or tool names.** Do not name an agent product or one host's tools. Write the
   action instead: "ask the user", "run this command", "read this file", "show the user the
   file".
3. **Two ways to run, always both.** Every step that uses the package shows the shell form and
   the Python form, because some hosts run notebook cells and have no terminal:
   ```
   Shell:   surveyor scan DATA --task classification --target y --json
   Python:  surveyor.survey(DATA, task="classification", target="y").model_dump(mode="json")
   ```
4. **Scripts** in `scripts/` use the standard library and the installed package only, run as
   `python scripts/x.py ...`, and expose the same logic as an importable function. Where a
   package function exists (digest, diff), the script is a thin wrapper.
5. **Paths** are relative to the skill folder. The working folder is `SURVEYOR_WORK_DIR` or
   `./surveyor-work`.
6. **No assumptions about the host's abilities** beyond 4.1: no sub-agents, no web access, no
   question widgets, no persistent memory.
7. **Host notes** that cannot be avoided (for example, how to install a package in a notebook
   cell) live in `references/hosts/<host>.md`, at most 40 lines each, and the skill body links
   to them with one neutral sentence: "If your environment has notes in `references/hosts/`,
   read the one that matches."

Lint (`tests/skills/test_portability.py`): front matter keys; a word list of product and tool
names that must not appear outside `references/hosts/`; every fenced shell example that calls
`surveyor` has a Python example in the same section; all relative links resolve.

Because the skills ship inside the package (R-09.23), skill and package versions always match.
SPEC-07's `check_env.py` reduces to "is `surveyor` importable, and does its version equal the
version stamped in this skill".

### 4.3 Installing skills on a host

```
surveyor skills list
surveyor skills path                       # where the packaged skills are
surveyor skills install --host HOST [--scope user|project|workspace] [--dest PATH] [--force]
surveyor skills instructions [--out FILE]  # single instruction file for hosts without skills
```

Install copies each skill folder into the host's skill directory. It refuses to overwrite a
different version without `--force`, and prints what it wrote.

`surveyor/_hosts.toml` (starting values; **verify each under R-09.1 before release**):

```toml
[claude-code]
user = "~/.claude/skills"
project = ".claude/skills"
instruction_file = "CLAUDE.md"

[codex]
user = "~/.agents/skills"
project = ".agents/skills"
instruction_file = "AGENTS.md"

[genie-code]
remote = "databricks"
user = "/Workspace/Users/{user}/.assistant/skills"
workspace = "/Workspace/.assistant/skills"
instruction_file = ""               # uses workspace or user instructions in settings

[generic]
instruction_file = "AGENTS.md"      # requires --dest for skills
```

`{user}` is filled from the environment (in Databricks, the current user name). If a host entry
is wrong or missing, `--dest` always works, and `skills instructions` covers hosts with no
skill support at all.

**Uploading.** For `genie-code`, if the process runs inside Databricks, install copies files as it
does for every host. Otherwise it uploads them with `databricks-sdk` (the `databricks` extra).

- Sign-in comes from the standard Databricks CLI profile or environment variables. Surveyor asks
  for no token and stores none (R-09.16).
- `{user}` is the signed-in user name, read from the workspace.
- Files are uploaded as plain files. A `.py` script must not turn into a notebook, because that
  strips its extension and breaks the links in `SKILL.md`.
- The default scope is `user`. `--scope workspace` changes what everyone in the workspace sees,
  so it lists the target workspace and skills and needs `--yes` or a typed confirmation.
- It never replaces a skill that Surveyor didn't install, or another version of one, without
  `--force`. It compares the version stamped in each skill.
- `--dry-run` prints the target and the file list and sends nothing.
- Errors use the SPEC-00 4.14 codes: `MISSING_EXTRA` without the SDK, `PERMISSION_DENIED` when the
  user can't write to the folder.

### 4.4 Notebook use

In a notebook the agent, the package and the data share one session. The whole flow in cells:

```python
%pip install "data-surveyor @ git+https://github.com/craigjurs/surveyor.git"   # or from PyPI
import surveyor
surveyor.skills.install(host="genie-code", scope="user")      # once
report = surveyor.survey("uc://main.sales.orders", task="classification", target="churned")
report                                                         # displays the HTML report
report.write_to("uc://main.surveyor")                          # optional
```

`references/hosts/genie-code.md` tells the agent to use notebook cells, `%pip` for installs, and
Python forms of every command.

### 4.5 Unity Catalog access

- **Spark backend:** `spark.table(name)` plus the sampling filter, then `.toPandas()`.
- **SQL backend:** `databricks.sql.connect(...)`, fetch with Arrow. Host, warehouse and
  credentials come from the standard Databricks environment variables or CLI profile. Nothing is
  stored by Surveyor.
- Either way the read happens as the person running it, so Unity Catalog permissions, row
  filters and column masks apply without any work from Surveyor.
- **Type mapping:** integers and floats as is; `DECIMAL` to float64 with a warning if precision
  exceeds 15 digits; `DATE` and `TIMESTAMP` to datetime64; `BOOLEAN` to bool; `STRING` to
  object; `ARRAY`, `MAP`, `STRUCT`, `VARIANT` and `BINARY` columns are excluded and listed in
  `warnings`.
- **Table version:** `DESCRIBE HISTORY <table> LIMIT 1` when permitted; otherwise `null`. An
  optional `version` parameter reads `VERSION AS OF`.

Source interface:

```python
class LoadedData(NamedTuple):
    frame: pd.DataFrame
    info: SourceInfo        # source_ref, table_version, total_rows, loaded_rows,
                            # sample_fraction, sampling_method, warnings

class DataSource(Protocol):
    scheme: str
    def describe(self, ref: str) -> TableInfo: ...
    def load(self, ref: str, *, columns: list[str] | None, task: TaskSpec,
             max_rows: int, seed: int, version: int | None = None) -> LoadedData: ...
```

### 4.6 Sampling

Let `N` be the row count and `M` = `connectors.max_load_rows` (default 1,000,000).

1. `N ≤ M`: load everything. `sample_fraction = 1`.
2. `N > M`, task is not forecasting: **hash sampling.** With `f = M / N`:
   `WHERE pmod(xxhash64(<seed literal>, c1, ..., ck), 1000000) < floor(f × 1000000)` over all
   selected, non-complex columns. Identical rows hash alike, so duplicates are kept or dropped
   together and the duplicate rate stays measurable. If the task has `groups`, hash the group
   columns only, so whole entities are kept. `sampling_method` is `"hash_rows"` or
   `"hash_groups"`.
3. Forecasting: never sample rows. If `N > M` and `groups` exist, sample whole series with the
   group hash. With no groups, fail with `TOO_LARGE_FOR_TASK` and a hint to aggregate to a
   coarser frequency or survey a view of a time window.
4. **Population estimates when sampled.** `quality.size` and `target.sample_sufficiency` use
   `total_rows` in place of the sample row count. `target.balance` reports class counts scaled by
   `1 / sample_fraction` and marks them `"estimated": true`. Other checks are unchanged. Each of
   these three checks moves up one MINOR version.
   `target.learning_curve` keeps its score. When the data is a sample and the check does not
   pass, its summary adds: "This was measured on a sample of {loaded_rows} rows. The table has
   {total_rows}." Its first recommendation becomes: "Raise `connectors.max_load_rows` and survey
   again before you collect more data." The check moves up one MINOR version. (Added in 3.2.0,
   proposal 0019.)
5. A Spark DataFrame passed directly is sampled the same way before conversion to pandas.
6. The dataset fingerprint is computed on the loaded frame.

### 4.7 Report tables

`<sink>.surveyor_runs`, one row per survey:

| Column | Type |
|---|---|
| run_id | string (first 16 hex of sha256 over fingerprint, config digest, versions, generated_at) |
| generated_at | timestamp |
| source_ref, table_version | string, long |
| task_type, target | string |
| overall_score, confidence | double |
| grade, verdict | string |
| n_blocking | int |
| total_rows, loaded_rows | long |
| sample_fraction | double |
| surveyor_version, rubric_version | string |
| fingerprint, config_digest | string |
| report_json | string (the full report) |

`<sink>.surveyor_checks`, one row per check per survey: `run_id`, `check_id`, `check_version`,
`category`, `title`, `score`, `severity`, `confidence`, `blocking`, `summary`,
`recommendations_json`, `evidence_json`.

Reports hold no raw rows (R-00.23), so these tables are safe to share more widely than the
data. They give history ("how has this table's score changed?") and let SQL-only tools, such as
a Genie Agent for business users, answer questions about results. `surveyor diff` accepts two
`run_id` values with `--from <sink>`.

### 4.8 Optional MCP adapter (C2)

Tools, each a one-line wrapper over the Python API: `surveyor_version`, `surveyor_list_tasks`,
`surveyor_list_checks`, `surveyor_explain_check`, `surveyor_profile`, `surveyor_scan`,
`surveyor_get_digest`, `surveyor_get_report` (by part; `full` refused above 200 KB),
`surveyor_diff`, `surveyor_get_playbook`, `surveyor_get_concept`. `data_ref` is a string
reference, never data. Stdio only, started by the host on the user's own machine, so it costs
nothing to keep available. Build it only when a host is wanted that can call MCP tools but can
neither run commands nor run Python.

### 4.9 Package layout additions

```
src/surveyor/skills.py                   # list, path, install, instructions
src/surveyor/_hosts.toml
src/surveyor/_skills/                    # built from skills/ (force-include)
src/surveyor/io/sources/__init__.py      # DataSource, registry, resolve()
src/surveyor/io/sources/unity_catalog.py
src/surveyor/io/sinks.py                 # report tables
src/surveyor/mcp/server.py               # C2 only
skills/*/references/hosts/<host>.md
deploy/agent_instructions.md             # generated
docs/databricks.md
docs/hosts/claude-code.md, codex.md, genie-code.md
```

## 5. Configuration

```toml
[connectors]
max_load_rows = 1_000_000
```

Extras: `databricks` (`databricks-sql-connector`, `databricks-sdk`) for the SQL backend only;
`mcp` for C2. Pins are chosen under R-09.1.

## 6. Evidence and output schema

`report.dataset` gains the fields in R-09.8. `report.run_id` is added (volatile, excluded from
the determinism comparison in R-00.18).

## 7. Tests

### 7.1 Automated

- **API and CLI parity** for every command (R-09.21).
- **Skill portability lint** (4.2) and packaged-skill equality with `skills/` (R-09.23).
- **Installer:** installs into a temporary folder for each registry host; refuses a version
  clash without `--force`; `--dest` works; `skills instructions` output is current.
- **Fake SQL backend** (DuckDB or pandas behind a `FakeConnection` that records statements):
  identifier validation and quoting; read-only statements only; sampling SQL per 4.6; type
  mapping; complex columns excluded with warnings.
- **Fake Spark:** a minimal stand-in object with `table`, `filter`, `count`, `toPandas`, enough
  to test backend selection and the duck-typed DataFrame path. If `pyspark` is installed, a
  `slow` test runs the real local Spark path.
- **Sampling logic** (pure Python reference of the hash filter): deterministic for a seed;
  duplicates kept together; groups kept whole; fraction within ±10% of the target; forecasting
  refuses row sampling.
- **Population estimates:** a 10% sample of a 2,000,000-row synthetic table gives `quality.size`
  based on 2,000,000; unsampled runs are byte-identical to earlier reports.
- **Report tables:** write to a local directory sink, read back, row counts and values match
  the report; two runs append; `surveyor diff --from` works on stored runs.
- **Notebook display:** `Report._repr_html_()` returns the self-contained HTML.
- **Marker-token leak test** (R-09.16).

### 7.2 Scenario tests

The S1 evaluation scenarios run twice: once with the agent using shell commands and once
restricted to the Python forms, with the same gates as SPEC-07 4.6.

### 7.3 Host acceptance checklists (`docs/hosts/<host>.md`)

Same six steps on every host, so results are comparable:

1. Install the package and the skills with the documented command.
2. Ask, without naming a skill: "Is this dataset ready for a churn model?" The survey skill
   loads on its own.
3. The agent runs the package (not its own analysis) and a report file exists.
4. Every score the agent states matches `surveyor digest` for that report.
5. Ask "why is the lowest check low?" The interpret skill answers from the concept docs.
6. Ask it to investigate the top issue. It follows the playbook and labels its numbers
   exploratory.

Genie Code adds: survey a `uc://` table the user can read; a table they cannot read fails with a
clear permission message; a table over the row limit is sampled and a second run gives the same
fingerprint; `write_to` creates the two report tables.

## 8. Calibration additions

One ladder: sample fraction 1.0 → 0.05 on a 400,000-row synthetic classification table. Overall
score must stay within ±0.05 of the unsampled score, so sampling does not shift verdicts.

## 9. Concept docs to write

`sampling-large-tables.md`, `using-surveyor-with-an-agent.md` (the contract in 4.1, in plain
words, with one example session per host).

## 10. Acceptance criteria

- [ ] S1 delivers R-09.21 to R-09.24 and R-09.28; the skills pass the portability lint.
- [ ] C1 delivers the rest except the MCP adapter; all tests in 7.1 and 7.2 pass.
- [ ] The build agent's own host checklist passes; the review packet lists which host
      checklists are still unverified.
- [ ] C2 is not started without the owner's request.

## 11. Open questions

- Publishing the skills to a Unity Catalog schema (`--host unity-catalog --dest catalog.schema`).
  Look again when the feature leaves Beta and the docs say that Genie Code loads skills from there.
- Text corpora for `finetune` and `rag` in Unity Catalog Volumes: add in Phase 6.
- Whether Genie Code loads skills from a Git folder directly, which would remove the install
  step. Check under R-09.1.
- Running checks natively in Spark for tables where a sample is not acceptable.

## 12. Change log

- 1.0.0 (2026-12-17): initial version (proposal 0002).
- 2.0.0 (2026-12-17): rewritten around host-neutral skills and in-session use (proposal 0003).
  Databricks App, HTTP MCP server and background jobs removed; MCP reduced to an optional stdio
  adapter; Python API parity, skill portability rules, skills installer, notebook use and
  report tables added.
- 3.0.0 (2026-12-17): R-09.21 functions renamed to `profile_data()` and `list_checks()`, because
  `surveyor.profile` and `surveyor.checks` are modules (proposal 0006).
- 3.1.0 (2026-12-17): install the skills into Databricks from a laptop, R-09.29 (proposal 0008,
  part A).
- 3.1.1 (2026-12-18): Codex reads skills from `~/.agents/skills` and `.agents/skills`, as its
  documentation says (proposal 0018).
- 3.2.0 (2026-12-18): the learning curve of a sampled table says that it is of the sample
  (proposal 0019).
