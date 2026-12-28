# Phase 7 review: the skill suite, finished

## Summary

Surveyor has two layers. The package measures. The skills teach an AI assistant how to use the
measurements. There are three skills: survey a dataset, explain a report, investigate a finding.
Phase 7 finishes the suite around them.

| What | In plain words |
|---|---|
| A guide, `docs/using-with-agents.md` | How the two layers work together, how to install the skills, and three example sessions. |
| A plugin and skill archives | Two more ways to get the skills: a plugin for Claude Code, and one `.skill` file for each skill on every GitHub release. |
| Evaluation | The triggering run you chose (option A). |

**This phase was built from the main branch, without the text phase.** You put Phase 6 in the
backlog on 2026-12-27. Pull request 18 stays a draft. Both branches call themselves 0.5.0, so
when the text phase comes back it becomes 0.6.0.

Nothing in this phase changes a score. The same data gets the same report as in 0.4.0.

## Changes after review

On 2026-12-28 you decided: "Skip the author skill". SPEC-07 planned a fourth skill,
`surveyor-check-author`, with which an assistant writes a check for a rule of your own. It was
built and has been taken out again:

- The skill folder, its template package, its test file, its 20 trigger prompts and 4 near
  misses, its evaluation scenario, fixture and graders are removed.
- The guide, the README, the changelog and the one-file instructions name three skills again.
- Proposal 0053 records the decision, and SPEC-07 is now 2.3.0 with three skills.
- The question about how much a custom check counts in the score is gone with the skill.

What stays as it was before this phase: a check from a plugin can still register through the
`surveyor.checks` entry point. Only the skill that guided an assistant through it is left out.

## What to check and why

1. **The guide.** `docs/using-with-agents.md` is the page a new user reads first. Check that
   the three example sessions sound like what you want an assistant to say.
2. **The plugin is for one product.** The skills themselves name no product. The plugin
   manifest is a packaging file for Claude Code only, next to `surveyor skills install`, which
   stays the main way and works everywhere.
3. **Nothing is published.** The release workflow now also creates a GitHub release with the
   archives, but only after the PyPI step that waits for your approval. No tag exists.
4. **The evaluation was the small one.** The 29 scenarios of the three skills were not run
   again in this phase. Their results are from the phase each was written in.
5. **I marked proposal 0053 Accepted** on the strength of your message. If you want it worded
   differently, say so.

## Spec versions implemented

SPEC-07 2.3.0 (the Phase 7 row of section 4.7).

## Requirements

| Requirement | Status | Tests |
|---|---|---|
| R-07.6 three skills, standard layout, under 500 lines | done | `test_the_three_skills_exist`, `test_skill_layout` |
| R-07.7 version stamp and environment check in every skill | done | `test_skill_states_its_version` |
| R-07.8, R-07.9 copies equal their sources | done | `test_copies_equal_their_sources`, `test_sync_finds_and_repairs_differences` |
| R-07.12 evaluation | run in part, see "Skill evaluation" | `test_evals.py` |
| R-07.13 `.skill` archives and plugin manifest | done | `test_one_archive_for_each_skill`, `test_the_plugin_manifest_bundles_the_skills`, `test_the_release_attaches_the_archives` |

`scripts/trace.py` now counts SPEC-07 as complete: 82 requirements in complete specs, none
without a test.

## What was built

- `docs/using-with-agents.md`, and links to it from the README and the short concept page.
- `skills/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. Both passed
  `claude plugin validate`. The plugin's version is stamped by `scripts/sync_skills.py`, so it
  cannot drift from the package.
- `scripts/build_skill_archives.py`: one archive for each skill, the same bytes every time.
- `.github/workflows/release.yml`: a last job, after the PyPI upload, creates the GitHub
  release with the three archives and the package files.
- Version 0.5.0, changelog, and the README's status line.

## Reference data walkthrough

No check changed in this phase, so there is no new result to walk through. The proof that
nothing moved is the benchmark below: every reference dataset scores as it did in 0.4.0.

## Test results

| Check | Result |
|---|---|
| `ruff check` and `ruff format --check` | clean |
| `mypy` (strict) | no issues in 116 source files |
| `pytest`, the skills tests and the tests this change touched | passed locally after the removal. The whole suite runs in CI on the pull request. |
| `scripts/trace.py` | 82 requirements in complete specs, 0 without a test |
| `scripts/sync_skills.py --check` | in sync |
| `claude plugin validate` | passed for the plugin and for the marketplace file (run before the removal; the manifest did not change) |

The slow tests were not run locally in this phase. No code they cover changed.

## Calibration

Nothing to calibrate: no check of the package changed. The full benchmark, from the data
already on this Mac: 116 expectations passed, none failed, and no score changed from 0.4.0.

## Skill evaluation

You chose option A on 2026-12-27. Full report: `reviews/skills-eval-2026-12-27.md`.

| Measure | Result | Gate | Met |
|---|---|---|---|
| Triggering, the 80 prompts of the three skills | 79 of 80, 99% | 90% | yes |

The run was made while the fourth skill was still installed, and was not repeated without it.

The one miss: a request to confirm a fix with a diff of two reports loaded the explain skill
and not the investigate skill. Both can do it.

Cost: $3.13 for the three scenario runs of the removed skill. The trigger run does not record
its cost. My estimate for both together was $12.

**Not run in this phase:** the 29 scenarios. Each passed its gates in the phase it was written
in (S1: 45 of 45 runs; Phases 3, 4 and 5 after their reruns). The three skills changed in one
way only since then: their version stamp. The full run is about $120 and is yours to ask for.

**Description tuning.** None made. The spec asks for tuning until triggering reaches 90%, and
every skill is above that as written.

## Deviations and decisions

- **The plugin's root is `skills/`, not the repository.** A plugin installs its whole root
  folder. With the repository as the root, every install would copy the reference data too.
- **Two tests held the version number 0.4.0.** Updated to 0.5.0.

## Proposals

- 0053, the suite has three skills: Accepted (your decision of 2026-12-28).

Still open from earlier phases: 0009 and 0027. Parked with the text phase: 0051 and 0052.

## Known limitations and risks

- The plugin and marketplace files follow the format in the Claude Code documentation as read
  on 2026-12-27, and pass its validator. I did not install the plugin from GitHub, because the
  files are not on the main branch yet.
- The release job that creates the GitHub release has never run. It runs only on a version
  tag, after your approval of the PyPI step.
- The checklists for Codex, and steps 5, 6 and 8 of the Genie Code checklist, are still not
  run.

## Acceptance criteria not met

- "Phase 7: all skills evaluated": met in part. Triggering was evaluated. The 29 scenarios
  were not run again.
- "Each of Phases 3 to 6 adds its playbooks and scenarios": Phase 6 is in the backlog, so its
  five playbooks and five scenarios are not on this branch.

## Questions for the reviewer

1. Whether to publish the skills to a public skills directory or marketplace is your call
   (SPEC-07 section 11). Nothing is published now.
2. Phase 8, the app, is optional in the plan. Build it, or stop here?
3. Does the Phase 7 review pass?
