---
spec_id: SPEC-INDEX
title: Surveyor specification index and governance
version: 1.3.1
status: Approved
last_updated: 2026-12-17
---

# Surveyor specifications

These documents are the **initial seeds** for Surveyor. They hold enough detail to rebuild the
package from an empty directory. When the code and a spec disagree, the spec is the source of
truth until an approved amendment changes it.

## What Surveyor is

Surveyor is a Python package that **surveys a dataset before you build on it**. You give it a
dataset and say what you plan to build (classification, regression, clustering, forecasting,
fine-tuning or retrieval). It returns:

- one overall fitness score from 0 to 1, with a letter grade and a GO / CAUTION / NO-GO verdict
- a score for each category (quality, target, coverage, information, temporal, text)
- the individual check results, each with evidence and a plain-language explanation

It sits at the **feasibility gate** of a data science project: between "we have data" and
"we start modelling". It judges whether the data is fit for the task. It does not fix the data.

## Two layers (proposal 0001)

- **The instrument**: the `data-surveyor` package (SPEC-00 to SPEC-06). It produces every number
  that someone will compare, gate on or calibrate: checks, scores, rubric, verdicts, report.
- **The technician**: an agent skill suite (SPEC-07). It frames the task, prepares messy data
  into the package's inputs, runs the package, explains the report, and investigates flagged
  problems.

**Works with any agent host (proposal 0003):** the package is reached through its CLI or its
Python API, which are equal. Any agent that can run a command or Python code and read skills can
use it: Genie Code in a Databricks notebook, Claude Code, Codex, or a future host. Skills name
no product; only the folder where each host keeps skills differs, and `surveyor skills install`
handles that. No language model runs inside the package and no service has to stay running. An
MCP adapter over stdio is optional (SPEC-09, milestone C2).

**The number rule:** any Surveyor score, grade, verdict or check metric comes from the package's
report, quoted exactly. Skills may compute other numbers while investigating, but label them
exploratory and never use them to change a Surveyor result. In short: if a number will be
compared or gated on, it belongs in code; if it is a decision about what to measure or what a
result means, it belongs in a skill.

## Spec list

| ID | File | Title | Version | Status |
|----|------|-------|---------|--------|
| SPEC-00 | `00-foundation.md` | Foundation: package, check contract, runner, report, test kit, agent interface | 3.2.0 | Approved |
| SPEC-01 | `01-profile-and-quality.md` | Loading, schema inference, `profile` command, basic quality checks | 4.1.0 | Approved |
| SPEC-02 | `02-tasks-and-scoring.md` | Task declaration, scoring rubric, supervised checks (v0.1 release) | 2.3.0 | Approved |
| SPEC-03 | `03-coverage.md` | Coverage: Sobol probes, discrepancy, holes, density, categorical cells | 1.1.0 | Approved |
| SPEC-04 | `04-information.md` | Information: SVD/FAMD spectrum, noise floor, conditioning, mutual information | 1.0.0 | Approved |
| SPEC-05 | `05-unsupervised-and-timeseries.md` | Clustering readiness and time series forecasting readiness | 1.1.0 | Approved |
| SPEC-06 | `06-genai.md` | Text corpora for fine-tuning and retrieval (RAG) | 1.1.0 | Approved |
| SPEC-07 | `07-skills.md` | Agent skill suite (replaces the chat tutor; runs from the end of Phase 2) | 2.2.0 | Approved |
| SPEC-08 | `08-app.md` | Streamlit app and optional HTTP service | 1.1.0 | Approved (optional) |
| SPEC-09 | `09-connectors.md` | Agent hosts and data connections: host-neutral skills, installer, notebook use, Unity Catalog loader, report tables (milestones S1 and C1; optional MCP in C2) | 3.2.0 | Approved |
| SPEC-CAL | `CAL-calibration.md` | Calibration benchmark (runs across all phases) | 1.0.0 | Approved |

Build order: 00 → 01 → 02 → skill milestone S1 → connector milestone C1 (SPEC-09) → 03 → 04 → 05 → 06 → 07 → 08 (optional).
SPEC-CAL starts in Phase 0 and grows with every phase. SPEC-07 starts with milestone S1 right
after Phase 2, and Phases 3–6 each add their skill content (playbooks, scenarios, task recipes).

Accepted proposals: `proposals/0001-hybrid-package-and-skills.md`,
`proposals/0002-mcp-server-and-unity-catalog.md` (superseded),
`proposals/0003-host-neutral-agents.md`,
`proposals/0004-error-messages-and-check-settings.md`, `proposals/0005-scoring-edge-cases.md`,
`proposals/0006-name-clashes-and-schema-versions.md`,
`proposals/0007-missing-value-markers.md`, `proposals/0008-databricks-skill-install.md` (part A),
`proposals/0010-exported-row-numbers.md`, `proposals/0011-reference-datasets.md`,
`proposals/0012-one-very-low-check-blocks-go.md`, `proposals/0013-outliers-on-a-log-scale.md`,
`proposals/0014-leakage-by-rank.md`, `proposals/0015-many-classes.md`,
`proposals/0016-long-tails-by-their-tails.md`, `proposals/0017-checked-columns.md`,
`proposals/0018-codex-skill-folders.md`,
`proposals/0019-learning-curve-on-a-sample.md`,
`proposals/0020-databricks-runtime-versions.md`.

## Spec format

Every spec starts with YAML front matter:

```yaml
spec_id: SPEC-03
title: Coverage
version: 1.0.0            # semantic version of the spec
status: Approved          # Draft | Approved | Implemented | Superseded
depends_on: [SPEC-00@^2, SPEC-01@^1, SPEC-02@^1]
last_updated: 2026-12-12
```

The body uses these sections in this order. A section can say "None" but must not be left out.

1. Purpose
2. Scope (in scope, out of scope)
3. Requirements: numbered `R-<spec>.<n>`, for example `R-03.7`
4. Design and algorithms: exact formulas, defaults and edge cases
5. Configuration: every key with its default
6. Evidence and output schema
7. Tests: planted-flaw tests and edge cases
8. Calibration additions
9. Concept docs to write (synced into the skill suite, SPEC-07)
10. Acceptance criteria (definition of done)
11. Open questions
12. Change log

## Requirement IDs and traceability

- Every requirement has an ID such as `R-03.7`. IDs are never reused, even after a requirement
  is removed. Mark removed ones as `R-03.7 (withdrawn in 1.1.0)`.
- Every requirement has at least one test marked `@pytest.mark.req("R-03.7")`.
- `scripts/trace.py` lists every requirement ID found in `specs/*.md`, every ID used in tests,
  and any requirement with no test. CI fails if an `Approved` or `Implemented` spec has an
  untested requirement in a phase that is marked complete.

## Versioning rules

Specs use semantic versioning:

| Change | Bump | Example |
|--------|------|---------|
| Changes behaviour, output schema, a formula, a default threshold, or a score mapping, so a rebuild would give different numbers | MAJOR | Changing the hole factor default from 1.5 to 2.0 |
| Adds something without changing existing results (new check off by default, new optional config key, new evidence field) | MINOR | Adding a new evidence field |
| Wording, typo, clarification that does not change behaviour | PATCH | Fixing a formula typo that the code already implemented correctly |

Code mirrors this:

- Each check has a `version` class attribute (semver). Changing its algorithm, defaults or score
  mapping bumps the check version in the same way.
- The scoring rubric file has its own `rubric_version`.
- Every report records the Surveyor version, the rubric version, every check version and the
  seed. Two runs with the same versions, seed, data and config must give identical reports
  (apart from timestamps and run times).

## Amendment process

The build agent must not silently depart from a spec. When a spec is wrong, ambiguous or
impossible to implement as written:

1. The agent writes `specs/proposals/NNNN-short-title.md` using the template below.
2. The agent records the issue in the phase review packet and continues with any work the issue
   does not block.
3. The reviewer approves, changes or rejects the proposal.
4. When approved, the agent edits the spec, bumps its version, adds a change log entry, updates
   `specs/CHANGELOG.md`, and sets the proposal status to `Accepted`.

Proposal template:

```markdown
---
proposal: 0001
title: <short title>
affects: [SPEC-03@1.0.0, R-03.7]
status: Proposed   # Proposed | Accepted | Rejected | Superseded
date: YYYY-MM-DD
---
## Problem
## Proposed change (exact new text or formula)
## Version impact (MAJOR / MINOR / PATCH and why)
## Evidence (test output, calibration numbers, references)
```

Small decisions that the specs leave open (a helper's name, an internal data structure) do not
need a proposal. Record them as short architecture decision records in `docs/adr/`.

## Glossary

- **Skill**: a folder of agent instructions, scripts and references (SPEC-07).
- **Playbook**: an investigation guide for a flagged check, used by the investigate skill.

- **Check**: one self-contained test of the data that returns a `CheckResult`.
- **Category**: a group of checks (quality, target, coverage, information, temporal, text).
- **Rubric**: per-task weights that combine check scores into category and overall scores.
- **Planted flaw**: a known defect injected into synthetic data so a test can prove a check
  finds it.
- **Probe**: a point placed in feature space (from a Sobol sequence) to look for gaps.
- **Blocking failure**: a failed check severe enough to force a NO-GO verdict on its own.
