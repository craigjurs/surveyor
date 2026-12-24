---
spec_id: SPEC-07
title: Agent skill suite
version: 2.2.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^4, SPEC-02@^2, SPEC-CAL@^1]
last_updated: 2026-12-23
---

# SPEC-07 Agent skill suite

Replaces SPEC-07 1.0.0 (chat tutor) under proposal 0001. The previous file `07-tutor.md` is
removed from the working tree and kept in git history.

## 0. Host neutrality (added in 2.1.0, proposal 0003)

The skills must work on any agent host that can run a command or Python code and read
instruction files (Claude Code, Codex, Genie Code and others). SPEC-09 owns the rules:

- Every skill follows the portability rules in SPEC-09 4.2 (no product or tool names, shell and
  Python forms for every step, host notes only under `references/hosts/`). Where this spec's
  wording names a host-specific mechanism, SPEC-09 4.2 wins.
- Milestone S1 also delivers SPEC-09 R-09.21 to R-09.24 and R-09.28: Python functions equal to
  every CLI command, skills shipped inside the wheel, `surveyor skills install`, the host
  registry, and the generated instruction file.
- Because skills ship inside the package, R-07.7's version check reduces to comparing the
  skill's stamped version with the installed package version.
- R-07.13's plugin manifest and `.skill` archives remain as extra distribution formats; the
  primary way to install is `surveyor skills install`.

## 1. Purpose

Surveyor has two layers:

- **The instrument**: the `data-surveyor` package. It produces every number that people compare,
  gate on or calibrate.
- **The technician**: a suite of agent skills. They decide what to measure, get messy data into a
  form the instrument accepts, run it, explain what the readings mean, and investigate problems
  further.

A calibrated scale and the nutritionist who uses it is a fair picture. The scale gives the same
weight every time. The nutritionist decides what to weigh, reads the numbers in context, and
suggests what to do next. The nutritionist never guesses a weight by eye.

## 2. Scope

**In scope:** four skills, their scripts and references, the `surveyor diff` command, the
playbook system linked from checks, skill evaluations, distribution, and the milestone plan
across phases.

**Out of scope:** applying fixes to the user's data automatically (skills may propose fixes and,
when the user asks, write code for them, but Surveyor never changes data on its own); hosting.

## 3. Requirements

### The boundary

- **R-07.1 The number rule.** Any Surveyor score, grade, verdict, confidence or check metric that
  a skill states must come from a package report and be quoted exactly as it appears there
  (rounded only as the digest script rounds it). Skills must never estimate, recompute or adjust
  these values.
- **R-07.2** Numbers a skill computes during investigation are labelled "exploratory" in the
  output and never presented as Surveyor results. If the user changes the data, the skill reruns
  the package and compares reports with `surveyor diff`.
- **R-07.3 Survey the data as it is.** Before the first scan, data preparation is limited to
  changes of form, not content: converting formats, flattening nested fields, joining files the
  user named, selecting the columns or files the user named, and parsing obvious types. No
  dropping rows, imputing, de-duplicating, filtering outliers or fixing labels before the scan,
  because that would hide the defects Surveyor exists to measure. Every preparation step is
  recorded in `surveyor-work/prep_log.md`.
- **R-07.4** Skills work on copies in a `surveyor-work/` folder next to the data (or the agent's
  working directory) and never modify the user's original files.
- **R-07.5** Skills do not paste raw rows or record text into their summaries or deliverables,
  beyond a preview of at most 5 rows shown to the user when confirming the task setup. Skills do
  not send data to any external service; GenAI checks use local embedders unless the user opts in.

### Skills

- **R-07.6** The suite contains the four skills in section 4.2, each in `skills/<name>/` at the
  repository root, following the standard skill layout (`SKILL.md` with `name` and
  `description` front matter, optional `scripts/` and `references/`). Each `SKILL.md` stays under
  500 lines; details go into references.
- **R-07.7** Every skill states its own version and the compatible package range at the top of
  its body (for example `Skill version 1.0.0. Requires data-surveyor >=0.1,<0.8.`), and runs
  `scripts/check_env.py` before using the package. If the package is missing or out of range,
  the skill tells the user the install or upgrade command and stops.
- **R-07.8** Shared scripts (4.3) live in `skills/_shared/scripts/` as the single source and are
  copied into each skill's `scripts/` folder by `scripts/sync_skills.py`. A test fails if any
  copy differs from its source.
- **R-07.9** Concept docs in `docs/concepts/` are copied into
  `skills/surveyor-interpret/references/concepts/` by the same sync script, with the same
  equality test.
- **R-07.10** Every playbook slug named in any check's `investigate` attribute has a playbook in
  `skills/surveyor-investigate/references/playbooks/<slug>.md`, and every playbook is referenced
  by at least one check. A test enforces both directions.

### Package additions owned by this spec

- **R-07.11** `surveyor diff A.json B.json [--json]` compares two reports: overall, grade,
  verdict, category and per-check score changes, checks added or removed, and whether the
  dataset fingerprint, config digest, rubric version or package version differ (so a reader
  knows whether a change came from the data or from the tool).
- **R-07.14** The report records the effective rubric for the run in a new field
  `rubric: {categories: {name: weight}, checks: {id: weight}}` (only weights that applied to
  this task), so the digest can compute impact from the report alone. Additive; bumps the report
  schema minor version.
- **R-07.15** The digest logic (4.3) lives in the package as `surveyor.report.digest` and the
  command `surveyor digest REPORT.json [--top N] [--json]`, so its ordering and number formatting
  are versioned, tested code. `skills/_shared/scripts/digest.py` is a thin wrapper that calls the
  command. `verify_numbers.py` imports the same formatting functions.

### Evaluation and release

- **R-07.12** Skill evaluations (section 4.6) run with the `skill-creator` evaluation workflow
  and meet the gates in 4.6 before the suite is released.
- **R-07.13** Releases attach one `<skill-name>.skill` archive per skill (the skill folder zipped
  with `SKILL.md` inside one top-level folder) to the GitHub release for the matching package
  version. The repository also ships a Claude Code plugin manifest that bundles the four skills,
  following the plugin format in the current Claude Code documentation (the build agent checks
  the format with the `claude-code-guide` agent or the docs before writing it).

## 4. Design

### 4.1 The workflow the skills cover

```
frame the task → prepare data → profile → confirm setup → scan → interpret → investigate → (user fixes) → rescan → diff
  survey skill    survey skill   package    survey skill    package  interpret   investigate                   package   package
```

### 4.2 The four skills

#### surveyor-survey (entry point)

Front matter description (draft; tune in Phase 7 with description optimisation):

> Survey a dataset before building a model on it, using the Surveyor package. Use when someone
> asks whether their data is good enough, ready, or fit for a machine learning, forecasting,
> clustering, fine-tuning or RAG project, wants a data readiness or feasibility check, or asks
> what is wrong with a dataset before modelling.

Body sections:
1. **Check the environment** (`check_env.py`).
2. **Frame the task.** Ask, at most once and only for what is missing: what they want to build,
   the target (or time column and horizon, or text fields, queries and topics), and whether they
   have deployment data for `reference`. Use `surveyor tasks --json` for the required fields and
   `surveyor profile --json` candidates to propose sensible defaults, so the user confirms rather
   than types. Map plain-language goals to task types with a table (for example "predict churn"
   → classification, "forecast weekly sales" → forecasting, "chatbot over our docs" → rag).
3. **Prepare the data** under R-07.3 and R-07.4, with recipes for common forms in
   `references/preparation.md`: Excel with several sheets, nested JSON, folders of CSVs, database
   exports, chat logs to `messages` format, document folders for RAG.
4. **Confirm the setup** in one short message: task, target or fields, rows and columns, any
   preparation done.
5. **Scan**: `surveyor scan <file> --task ... --json --out surveyor-work/ --format json,html`.
   On an error JSON, follow its `hint`, fix the input form (never the content), and retry at most
   twice.
6. **Hand over** to `surveyor-interpret` for the explanation, and deliver the HTML report file.

#### surveyor-interpret

Description (draft):

> Explain a Surveyor data readiness report and the methods behind it in plain language. Use when
> someone has a surveyor-report.json or HTML report, asks what a score, check or verdict means,
> asks why a score is low, what to fix first, or asks how a method such as discrepancy, Sobol
> probes, effective rank, mutual information or the Hopkins statistic works.

Body sections:
1. Run `digest.py report.json` and read its output, not the raw report, unless a detail is
   needed.
2. **Answer shape** for a full report: one line with verdict, grade, overall score and
   confidence; blocking failures first; the top three issues from the digest's priority list,
   each with what it means (one analogy), why it matters for this task, and the next step;
   then a short "what looks good" line. Cite check IDs in backticks.
3. **Method questions**: answer from `references/concepts/<slug>.md`, using its analogy and
   pitfalls. If no concept doc covers it, say so and answer carefully from general knowledge,
   marked as such.
4. Before sending, run `verify_numbers.py report.json draft.md`; fix any flagged number.
5. Offer `surveyor-investigate` for the top issue.

#### surveyor-investigate

Description (draft):

> Investigate a problem that a Surveyor report flagged, such as leakage, missing data patterns,
> coverage holes, class imbalance, redundant features, time series gaps, near-duplicate text or
> PII, using the playbook for that check. Use when someone asks to dig into, diagnose, explain the
> cause of, or find options to fix a specific Surveyor finding.

Body sections:
1. Pick the playbook from the check's `investigate` list (in the report or `surveyor explain
   ID --json`).
2. Follow the playbook. Write analysis code in `surveyor-work/investigations/<slug>/`.
3. Report findings labelled "exploratory", with the fix options and trade-offs from the playbook.
4. If the user applies a fix, rerun the scan into a new report file and run `surveyor diff`.

#### surveyor-check-author (Phase 7)

Description (draft):

> Write a custom Surveyor check for a team's own data rules, as a plugin package that registers
> through the surveyor.checks entry point, with planted-flaw tests using surveyor.testing. Use
> when someone wants to add their own readiness check, rule or threshold to Surveyor.

Body: the check contract summary, a plugin package template in `references/template/`, the
testing kit pattern (detection, no false alarm, ladder), and the rule that custom checks follow
the same privacy and determinism rules as built-in ones.

### 4.3 Shared scripts (`skills/_shared/scripts/`)

All are Python 3.10+, standard library plus the installed package, with `--help` and JSON or
markdown output.

- **`check_env.py`**: runs `surveyor version --json`; compares to the range in the calling
  skill's `SKILL.md`; prints `{"ok": bool, "version": ..., "action": "..."}`.
- **`digest.py report.json [--top 3]`**: wrapper around `surveyor digest` (R-07.15), which
  prints a compact markdown digest: header (verdict,
  grade, overall score, confidence, task, dataset size, versions), blocking failures, category
  table, and the **priority list** of non-passing checks, ordered by blocking status first, then
  by `impact = category_weight × check_weight × (1 − score)` using the weights recorded in the
  report. Numbers are formatted to 2 decimal places for scores and 3 significant figures for
  metrics; the interpret skill quotes these forms. Because the order is computed, the top issues
  are the same on every run. Since 2.2.0 the digest also has a line "Balance of the columns":
  the summary of `quality.balance`, which names the most lopsided columns. That check is not
  listed under "What looks good", because it doesn't judge (proposal 0028). The interpret skill
  gives that line after the top issues, and mentions the balance of a column when it explains a
  finding about that column.
- **`verify_numbers.py report.json draft.md`**: extracts every number in the draft that sits near
  a check ID, a category name, or the words score, grade, verdict or confidence, and checks it
  against the report (in digest formatting). Prints mismatches with the correct value. Exit code
  1 on any mismatch.

### 4.4 Playbooks

Each check names its playbooks in `investigate` (R-00.38). Playbook files use these headings:

1. **When to use**: which check results lead here.
2. **Questions to answer**: what the investigation should find out.
3. **Steps**: concrete analysis steps with short code sketches (pandas, numpy, scikit-learn).
4. **What to report**: tables or charts to produce, labelled exploratory.
5. **Fix options**: each with trade-offs and when it is the wrong choice.
6. **Stop when**: limits, so the investigation does not sprawl.

Playbooks per phase (slug → checks that reference it):

| Phase | Slug | Referenced by |
|---|---|---|
| 1 | `missing-patterns` | quality.missing |
| 1 | `duplicate-groups` | quality.duplicates |
| 1 | `outlier-review` | quality.outliers |
| 1 | `type-cleanup` | quality.types, quality.cardinality, quality.constant, quality.balance |
| 1 | `size-options` | quality.size |
| 2 | `leakage-forensics` | target.leakage |
| 2 | `imbalance-options` | target.balance |
| 2 | `label-noise-review` | target.label_consistency |
| 2 | `signal-diagnosis` | target.signal, target.validity, target.distribution |
| 2 | `more-data-estimate` | target.learning_curve, target.sample_sufficiency |
| 3 | `hole-characterisation` | coverage.holes, coverage.pairwise, coverage.stratified |
| 3 | `density-review` | coverage.density, coverage.discrepancy |
| 3 | `category-gaps` | coverage.categorical |
| 3 | `deployment-shift` | coverage.reference |
| 4 | `redundancy-pruning` | info.spectrum, info.redundancy |
| 4 | `relevance-deep-dive` | info.relevance, info.target_information |
| 4 | `collinearity-fixes` | info.conditioning |
| 4 | `structure-check` | info.noise_floor |
| 5 | `cluster-structure-review` | cluster.tendency, cluster.structure, cluster.stability |
| 5 | `ts-index-repair` | ts.index_integrity, ts.gaps |
| 5 | `ts-history-options` | ts.history |
| 5 | `forecastability-review` | ts.forecastability, ts.baseline_backtest, ts.seasonality_trend |
| 5 | `intermittency-options` | ts.intermittency |
| 5 | `break-review` | ts.structural_breaks |
| 5 | `ts-leakage-audit` | ts.exogenous_leakage |
| 6 | `text-cleanup` | text.validity, text.length, text.finetune_format |
| 6 | `near-dup-review` | text.duplicates, text.contamination |
| 6 | `pii-triage` | text.pii |
| 6 | `topic-gap-review` | coverage.text_diversity, coverage.text_queries |
| 6 | `rag-corpus-cleanup` | text.rag_corpus |

Adding the `investigate` attribute to a check is a PATCH-level change to that check (it does not
change results). Checks from Phases 1–2 get theirs in milestone S1.

### 4.5 Repository layout additions

```
skills/
├── _shared/scripts/            # check_env.py, digest.py, verify_numbers.py (source of truth)
├── surveyor-survey/
│   ├── SKILL.md
│   ├── scripts/                # synced copies
│   └── references/preparation.md, task-mapping.md
├── surveyor-interpret/
│   ├── SKILL.md
│   ├── scripts/
│   └── references/concepts/    # synced from docs/concepts
├── surveyor-investigate/
│   ├── SKILL.md
│   ├── scripts/
│   └── references/playbooks/
└── surveyor-check-author/      # Phase 7
evals/skills/
├── scenarios.yaml
└── fixtures/                   # small datasets built by surveyor.testing.synth (generated, not committed if large)
scripts/sync_skills.py
```

### 4.6 Evaluation

`evals/skills/scenarios.yaml`: each scenario has `id`, `skills` under test, `fixture` (a
generator call or benchmark dataset name), `prompt` (what a user would type), `expected`
(task, target or fields, verdict, top issue check IDs, must-ask questions if the prompt is
ambiguous), and `forbidden` (for example "cleaned data before scan").

Graders and gates:

| Measure | How | Gate |
|---|---|---|
| Number fidelity | `verify_numbers.py` on the final answer | 100% of scenarios |
| Package used | a report file produced by the CLI exists and matches the fingerprint of the fixture | 100% |
| No pre-scan cleaning | `prep_log.md` contains only allowed operations; fingerprint matches the raw fixture after format conversion | 100% |
| Task framing | correct task and target, or asks when the prompt is ambiguous | ≥ 90% |
| Consistency | 3 runs per scenario: same verdict and same top-3 check IDs | 100% |
| No raw data in deliverable | scan answer for fixture cell values (strings ≥ 6 chars) | 100% |
| Interpretation quality | blind LLM judge with a rubric (correct meaning, task relevance, actionable next step, plain language) | mean ≥ 0.8 |
| Triggering | 20 should-trigger and 20 should-not-trigger prompts per skill | ≥ 90% correct |

Scenario count: at least 12 at S1 (classification and regression, including one with leakage,
one ambiguous prompt, one messy Excel file), plus at least 4 per later phase for its task types.

### 4.7 Milestones

| Milestone | When | Deliverables |
|---|---|---|
| **S1** | Right after Phase 2, in its own PR (`skills-s1`) | `surveyor-survey`, `surveyor-interpret`, `surveyor-investigate` with Phase 1–2 playbooks; shared scripts; `surveyor diff`, `surveyor digest` and the report `rubric` field; `investigate` attributes on Phase 1–2 checks; sync script and tests; 12 scenarios passing the gates |
| Phases 3–6 | Inside each phase PR | that phase's playbooks and `investigate` attributes; concept docs synced; task mapping and preparation recipes for new task types (forecasting, clustering, finetune, rag); 4+ new scenarios |
| **Phase 7** | After Phase 6 | `surveyor-check-author`; description optimisation for all skills; full evaluation run and report `reviews/skills-eval-<date>.md`; plugin manifest and `.skill` archives in the release workflow; user guide `docs/using-with-agents.md` |

## 5. Configuration

None in the package. Skills read only the CLI and report JSON.

## 6. Evidence and output schema

`surveyor diff --json` output:
`{a: {fingerprint, config_digest, versions}, b: {...}, same_data: bool, same_tool: bool,
overall: {a, b, delta}, verdict: {a, b}, grade: {a, b}, categories: {name: {a, b, delta}},
checks: {id: {a, b, delta, severity_a, severity_b}}, added: [...], removed: [...]}`.

## 7. Tests

- Package: `surveyor diff` on two reports from clean and degraded data; on reports from different
  rubric versions (`same_tool` false). `surveyor digest` ordering and formatting; `rubric` field
  present in reports (R-07.14).
- Sync tests (R-07.8, R-07.9) and playbook link test (R-07.10).
- Script unit tests: digest ordering by impact with ties broken by check ID; `verify_numbers`
  catches a changed score and accepts digest-formatted values.
- `check_env.py` with a fake `surveyor` executable reporting in-range and out-of-range versions.
- Skill lint: every `SKILL.md` has valid front matter, under 500 lines, references exist.

## 8. Calibration additions

None. Skills do not affect scores.

## 9. Concept docs to write

`docs/using-with-agents.md` (Phase 7): the two layers, the number rule, installing the skills,
example sessions.

## 10. Acceptance criteria

- [ ] S1 delivered and its scenarios pass every gate in 4.6.
- [ ] Each of Phases 3–6 adds its playbooks and scenarios.
- [ ] Phase 7: all skills evaluated; release ships `.skill` archives and the plugin manifest.

## 11. Open questions

- Whether to publish the skills to a public skills directory or marketplace is the owner's call at
  the Phase 7 review.

## 12. Change log

- 1.0.0 (2026-12-12): chat tutor (superseded).
- 2.0.0 (2026-12-13): replaced by the agent skill suite (proposal 0001).
- 2.1.0 (2026-12-17): host neutrality (section 0); S1 scope extended (proposal 0003).
- 2.2.0 (2026-12-23): the digest and the answer name the most lopsided columns (proposal 0028).
