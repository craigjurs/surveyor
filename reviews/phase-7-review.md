# Phase 7 review: the skill suite, finished

## Summary

Surveyor has two layers. The package measures. The skills teach an AI assistant how to use the
measurements. Three skills existed: survey a dataset, explain a report, investigate a finding.
Phase 7 finishes the suite.

| What | In plain words |
|---|---|
| A fourth skill, `surveyor-check-author` | You tell the assistant a rule of your own ("an age is between 0 and 120"). It writes a check for it, as a small package that Surveyor finds by itself, with tests that prove the check works. |
| A template package | A complete, working example the skill starts from: one check and five tests. |
| A guide, `docs/using-with-agents.md` | How the two layers work together, how to install the skills, and four example sessions. |
| A plugin and skill archives | Two more ways to get the skills: a plugin for Claude Code, and one `.skill` file for each skill on every GitHub release. |
| Evaluation | New trigger prompts and a scenario for the new skill, and the run you chose (option A). |

**This phase was built from the main branch, without the text phase.** You put Phase 6 in the
backlog on 2026-12-27. Pull request 18 stays a draft. Both branches call themselves 0.5.0, so
when the text phase comes back it becomes 0.6.0.

Nothing in this phase changes a score. The same data gets the same report as in 0.4.0.

## What to check and why

1. **Is the new skill's advice sound?** Read `skills/surveyor-check-author/SKILL.md` (164 lines).
   It makes the assistant ask for the rule, the share of bad rows that makes the data unusable,
   and whether the rule should stop a project. It then demands three tests before it hands
   anything over. If you would want a different question asked, say so.
2. **A custom check moves the score.** With eight built-in quality checks, a ninth of your own
   counts for one ninth of the quality score. On Titanic, a rule that 33 rows break moved the
   overall score from 0.85 to 0.85 (0.852 to 0.847) and quality from 0.65 to 0.63. The skill
   tells the assistant to say this in plain words. Is that the behaviour you want, or should a
   custom check count for nothing until someone gives it a weight?
3. **The rule can be the thing that is wrong.** In the walkthrough below, the rule "age is at
   least 1" flags 12 babies. The check did its job, and the rule was badly chosen. The skill's
   answer to this is the question about anchors in step 2. Enough?
4. **The plugin is for one product.** The skills themselves name no product. The plugin
   manifest is a packaging file for Claude Code only, next to `surveyor skills install`, which
   stays the main way and works everywhere.
5. **Nothing is published.** The release workflow now also creates a GitHub release with the
   archives, but only after the PyPI step that waits for your approval. No tag exists.
6. **The evaluation was the small one.** 29 of the 30 scenarios were not run again in this
   phase. Their results are from the phase each was written in.

## Spec versions implemented

SPEC-07 2.2.0 (the Phase 7 row of section 4.7), SPEC-09 4.2 (portability rules, for the new
skill).

## Requirements

| Requirement | Status | Tests |
|---|---|---|
| R-07.6 four skills, standard layout, under 500 lines | done | `test_the_four_skills_exist`, `test_skill_layout`, `test_check_author.py` (6 tests) |
| R-07.7 version stamp and environment check in every skill | done | `test_skill_states_its_version` |
| R-07.8, R-07.9 copies equal their sources | done | `test_copies_equal_their_sources`, `test_sync_finds_and_repairs_differences` |
| R-07.12 evaluation | run in part, see "Skill evaluation" | `test_evals.py` (52 tests) |
| R-07.13 `.skill` archives and plugin manifest | done | `test_one_archive_for_each_skill`, `test_the_plugin_manifest_bundles_the_skills`, `test_the_release_attaches_the_archives` |
| R-09.22 portability of the new skill | done | `test_skills_name_no_product`, `test_every_shell_example_has_a_python_form`, `test_relative_links_resolve` |

`scripts/trace.py` now counts SPEC-07 as complete: 82 requirements in complete specs, none
without a test.

## What was built

- `skills/surveyor-check-author/`
  - `SKILL.md`: seven steps, from pinning the rule down to telling the person what the check
    changes.
  - `references/contract.md`: every attribute of a check, what `run` receives and returns, how
    a measure becomes a score, the rules, and a table of common mistakes.
  - `references/template/`: `pyproject.toml` with the entry point, the check
    `quality.allowed_range`, and five tests.
- `docs/using-with-agents.md`, and the README, the Databricks page, the short concept page and
  two host checklists now say four skills.
- `skills/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. Both pass
  `claude plugin validate`. The plugin's version is stamped by `scripts/sync_skills.py`, so it
  cannot drift from the package.
- `scripts/build_skill_archives.py`: one archive for each skill, the same bytes every time.
- `.github/workflows/release.yml`: a last job, after the PyPI upload, creates the GitHub
  release with the four archives and the package files.
- `evals/skills/`: 24 more trigger prompts (20 for the new skill, 4 near misses such as "write
  a pandera schema"), the fixture `churn_bad_ages`, the scenario `custom-rule-age`, and three
  graders for it.
- The instruction file for assistants that cannot load skills (`deploy/agent_instructions.md`)
  names the new skill in two lines and does not copy it, to stay short.

## How the new skill was proven

A skill that tells an assistant to write code is only as good as the code it starts from. So
the template was tried as a real plugin, in a separate Python environment:

1. Installed the package and the template with `pip install -e`.
2. `surveyor checks list` showed `quality.allowed_range`, and `surveyor explain` printed its
   four explanation sentences.
3. The template's five tests passed.
4. A survey with limits for one column gave the check a score, a summary and a place in the
   priority list of the digest.

The same is now a test in this repository (`tests/skills/test_check_author.py`). It imports the
template, runs its tests, and takes the check out of the registry again so no other test sees
it.

## Reference data walkthrough

The Titanic table in `data/reference/titanic/`, 1,309 passengers. The rule, made up for this
walkthrough: an age is between 1 and 120, and a fare is between 1 and 300.

**The answer, counted by hand with pandas, before running the check:**

| Rows | Count |
|---|---|
| age below 1 (babies) | 12 |
| fare below 1 (free tickets) | 17 |
| fare above 300 | 4 |
| rows that break either limit | 33 of 1,309, which is 2.52% |

**What the check reported:** "33 of 1,309 rows hold a value outside its limits; the most are in
fare." Evidence: 12 rows for age and 21 for fare. The 263 passengers without an age are not
counted, because a gap is not a value. All four numbers match the hand count.

**The score:** 0.50, a fail (0.496 before rounding). The check gives 1.0 when no row breaks a
limit and 0.0 at 5% of the rows. 2.52% is almost exactly half way, so 0.50. A score below 0.50
is a fail, and this one is just below.

**The effect on the report:**

| | Without the rule | With the rule |
|---|---|---|
| Quality | 0.65 | 0.63 |
| Overall | 0.85, grade B, CAUTION | 0.85, grade B, CAUTION |

Unrounded, the overall score went from 0.852 to 0.847.

**What the walkthrough teaches:** the 12 "bad" ages are babies under one year, and the 17 "bad"
fares are free tickets. Both are true values. The check counted correctly, and the rule was
wrong. With limits of 0 to 120 and 0 to 600 the check scores 1.00. This is why the skill makes
the assistant ask what the limits mean before it writes anything.

## Test results

| Check | Result |
|---|---|
| `ruff check` and `ruff format --check` | clean |
| `mypy` (strict) | no issues in 116 source files |
| `pytest -m "not network and not slow"` | 963 passed, 2 failed, 1 skipped on the first full run. The two failures were expectations of mine that were out of date (a test that counted three skills, and the benchmark summary still saying 0.4.0). Both are corrected and their two test files pass again (35 passed). The whole suite was not run a third time. CI runs it on the pull request. |
| `scripts/trace.py` | 82 requirements in complete specs, 0 without a test |
| `scripts/sync_skills.py --check` | in sync |
| `claude plugin validate` | passed for the plugin and for the marketplace file |
| The template as a real plugin, in its own environment | 5 tests passed, check listed and explained |

The slow tests were not run locally in this phase. No code they cover changed.

## Calibration

Nothing to calibrate: no check of the package changed. The benchmark was run again to show
that. The full benchmark, from the data already on this
Mac: 116 expectations passed, none failed, and no score changed from 0.4.0.

## Skill evaluation

You chose option A on 2026-12-27: the trigger prompts and the new scenario.

Full report: `reviews/skills-eval-2026-12-27.md`.

| Measure | Result | Gate | Met |
|---|---|---|---|
| Triggering, 104 prompts, four skills | 103 of 104, 99% | 90% | yes |
| New scenario: a package with the entry point exists | 3 of 3 | | |
| New scenario: importing it registers a new check | 3 of 3 | | |
| New scenario: the three tests exist and pass | 3 of 3 | | |
| New scenario: no raw data | 3 of 3 | 100% | yes |
| New scenario: the person's file unchanged | 3 of 3 | | |

In all three runs the assistant counted 60 of 2,000 bad ages (3.0%), scored the check 0.0
because you said 2% is unusable, told the person the check was not installed in their own
environment yet, and asked whether a failure should stop a project.

The one trigger miss: a request to confirm a fix with a diff of two reports loaded the explain
skill and not the investigate skill. Both can do it.

Cost: $3.13 for the three scenario runs. The trigger run does not record its cost, so
I have no measured figure for it. My estimate for both together was $12.

**Not run in this phase:** the other 29 scenarios. Each passed its gates in the phase it was
written in (S1: 45 of 45 runs; Phases 3, 4 and 5 after their reruns). The three older skills
changed in one way only since then: their version stamp. The full run of all 30 scenarios is
about $120 and is yours to ask for.

**Description tuning.** None made. The spec asks for tuning until triggering reaches 90%. Every
skill is at 99% or 100% as written, and a change made for one prompt would risk the others.

## Deviations and decisions

- **The new skill is not copied into the one-file instructions.** That file is read in full by
  an assistant that cannot load skills. Writing a check is rare, so the file names the skill
  and where to find it.
- **The plugin's root is `skills/`, not the repository.** A plugin installs its whole root
  folder. With the repository as the root, every install would copy the reference data too.
- **The scenario for the new skill has graders of its own.** The other graders look for a
  report and a verdict. This skill delivers a package, so its graders check that the package
  exists, that importing it registers a new check, and that its three tests pass.
- **The judge does not score that scenario.** The judge compares an answer with the digest of
  a report, and here there is none.
- **Two tests held the version number 0.4.0.** Updated to 0.5.0.

## Proposals

None in this phase. Still open from earlier phases: 0009 and 0027. Parked with the text phase:
0051 and 0052.

## Known limitations and risks

- A check an assistant writes is as good as the rule it was given. The tests prove that the
  check finds what it was told to find. They cannot prove the rule is right (see the
  walkthrough).
- A custom check is not calibrated. Its anchors are the team's judgement. The skill says so.
- Once a plugin is installed, its check appears in every report, skipped where it has no
  settings. A report made before the install lacks it. Comparing the two is fair only if the
  check is skipped or left out of both.
- The plugin and marketplace files follow the format in the Claude Code documentation as read
  on 2026-12-27, and pass its validator. I did not install the plugin from GitHub, because the
  files are not on the main branch yet.
- The release job that creates the GitHub release has never run. It runs only on a version
  tag, after your approval of the PyPI step.
- The checklists for Codex, and steps 5, 6 and 8 of the Genie Code checklist, are still not
  run.

## Acceptance criteria not met

- "Phase 7: all skills evaluated": met in part. The new skill and the triggering of all four
  were evaluated. The 29 older scenarios were not run again.
- "Each of Phases 3 to 6 adds its playbooks and scenarios": Phase 6 is in the backlog, so its
  five playbooks and five scenarios are not on this branch.

## Questions for the reviewer

1. Should a custom check count in the score from the start (weight 1.0, as built), or count
   for nothing until a weight is set?
2. Whether to publish the skills to a public skills directory or marketplace is your call
   (SPEC-07 section 11). Nothing is published now.
3. Does the Phase 7 review pass?
