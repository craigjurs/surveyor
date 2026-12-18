# Skill milestone S1 review: Skill suite, first cut

## Summary

Surveyor now comes with three skills that teach an AI assistant how to use it: one runs the survey,
one explains the report, and one follows up a single finding. `surveyor skills install` puts them
where Claude Code, Codex or Genie Code looks for skills. Two new commands support them:
`surveyor digest` summarises a report, and `surveyor diff` compares two.

All 655 tests pass, calibration is unchanged at 57 of 57, and every S1 requirement has a
test. Nothing has been published.

**One part is not finished: the full skill evaluation has not run.** Three pilot scenarios ran with
fresh agents and passed every automatic grader. The full run (15 scenarios, 3 runs each, a judge,
and 80 trigger prompts) uses your Claude usage, so its size is your decision. See
[Skill evaluation](#skill-evaluation) and the questions at the end.

## What to check and why

You don't need to read the code. These steps take about 20 minutes.

1. **Install the skills and ask a question in your own words.**

   ```bash
   surveyor skills install --host claude-code --scope project
   ```

   Then open Claude Code in this folder and type: "Is data/reference/titanic/titanic.csv good
   enough to predict the survived column?" *Why:* this is what a user will do. You can judge
   whether the answer is clear, and whether it asked you anything it should not have needed to.
2. **Check one number in the answer against the report.** Pick any score the assistant quoted and
   find it in `surveyor-work/surveyor-report.html`. *Why:* the main rule of the skills is that the
   assistant never makes up or rounds a Surveyor number. A script checks this, and you can check
   the script.
3. **Say "yes, investigate the top issue".** *Why:* the investigation skill is the one that computes
   its own numbers. Every such number should be labelled "exploratory", and none of your data rows
   should appear in the answer.
4. **Read one skill file,** for example
   [`skills/surveyor-survey/SKILL.md`](../skills/surveyor-survey/SKILL.md). *Why:* this text is the
   product. If a rule in it seems wrong to you, it is wrong for every user.
5. **Read the three pilot answers** under [Skill evaluation](#skill-evaluation). *Why:* the graders
   check facts. Only a person can say whether the tone and length are right.
6. **Answer the questions at the end.** *Why:* the full evaluation and one spec change wait for
   you.

On the pull request page, also check that the CI checks are green.

**Do not run `surveyor skills install --host genie-code` unless you mean it.** It uploads to your
Databricks workspace with your sign-in. `--dry-run` shows what it would do. I never ran it for
real.

## Spec versions implemented

SPEC-07@2.1.0, the S1 row of section 4.7. SPEC-09@3.1.0: R-09.1 for the hosts, R-09.21 to R-09.24,
R-09.28 and R-09.29. Package version 0.1.1, report schema 1.3.

## Requirements

From `python scripts/trace.py`: 141 requirements in `specs/`, 65 in finished specs, 0 of those
untested. SPEC-07 and SPEC-09 are not finished specs yet, so the table below lists their S1
requirements by hand.

| ID | Status | Test(s) |
|---|---|---|
| R-07.1 number rule | done | `test_scripts::test_verify_catches_a_changed_number`, `test_verify_accepts_what_the_digest_shows` and 4 more |
| R-07.2 exploratory label | done | `test_scripts::test_verify_skips_what_is_marked_exploratory`, `test_skill_files::test_playbook_headings` |
| R-07.3 survey as it is | done | `test_evals::test_graders_catch_cleaning_before_the_scan`, `test_skill_files::test_the_rules_are_in_the_skills` |
| R-07.4 work on copies | done | `test_evals::test_a_converted_workbook_counts_as_the_same_data` |
| R-07.5 no raw rows | done | `test_evals::test_graders_catch_a_wrong_number_and_raw_data` |
| R-07.6 the skills | done for the three of S1 | `test_skill_files::test_skill_layout` |
| R-07.7 version line | done | `test_skill_files::test_skill_states_its_version`, `test_scripts::test_check_env_with_a_fake_command` |
| R-07.8, R-07.9 copies in sync | done | `test_skill_files::test_copies_equal_their_sources`, `test_sync_finds_and_repairs_differences` |
| R-07.10 playbooks | done | `test_skill_files::test_every_playbook_is_linked_from_a_check_and_back` |
| R-07.11 diff | done | `test_digest::test_diff_of_clean_and_degraded_data` and 3 more |
| R-07.12 evaluation | **partial** | The scenarios, datasets and graders are built and tested (`test_evals`, 11 tests). The pilot ran. The full run has not |
| R-07.13 release archives | not in S1 | |
| R-07.14 rubric in the report | done | `test_digest::test_the_report_holds_the_weights_that_applied` |
| R-07.15 digest | done | `test_digest::test_the_priority_list_is_ordered_by_impact` and 5 more |
| R-09.1 check the hosts' docs | done | `docs/adr/0018-agent-hosts.md` |
| R-09.21 a function for every command | done | `test_parity::test_command_and_function_agree` and 5 more |
| R-09.22 host-neutral skills | done | `test_skill_files::test_skills_name_no_product`, `test_every_shell_example_has_a_python_form`, `test_relative_links_resolve` |
| R-09.23 skills in the wheel | done | `test_install::test_the_wheel_holds_the_skills` (slow) |
| R-09.24 hosts are data | done | `test_install::test_hosts_are_data`, `test_install_for_each_host` and 7 more |
| R-09.28 one instruction file | done | `test_install::test_the_committed_instruction_file_is_current` |
| R-09.29 install into Databricks | done with a stand-in workspace | `test_install::test_upload_gives_the_same_files` and 9 more |

## What was built

**The skills** (`skills/`):

| Skill | What it tells the assistant to do |
|---|---|
| `surveyor-survey` | Check the installed version. Work out the task and the target, asking once if something is missing. Change the form of the data only (for example Excel to CSV), and log each step. Scan. Hand over to the next skill |
| `surveyor-interpret` | Read the digest. Answer in a fixed shape: verdict line, blocking failures, top three issues with meaning, why it matters and next step, then what looks good. Run `verify_numbers.py` on the draft before sending |
| `surveyor-investigate` | Pick the playbook that the check names. Answer its questions on a copy of the data. Label every number of its own "exploratory". Offer fix options, and a rescan with `surveyor diff` |

Ten playbooks cover the 15 checks of Phases 1 and 2. Every check names its playbooks in a new
`investigate` field, and a test fails if a playbook is missing or unused.

**In the package:**

- `surveyor digest REPORT`: verdict, categories, and the checks that did not pass in order of
  impact (`category weight × check weight × (1 − score)`), blocking failures first.
- `surveyor diff A B`: what changed between two reports, and whether the data and the tool were
  the same.
- `surveyor skills list | path | install | instructions`.
- The report now records the weights that applied (`rubric`), so the digest can rank without the
  package's rubric file. Report schema 1.3; older reports still load.
- A Python function for each of the 13 commands.

**Three scripts inside each skill:** `check_env.py` (is the right package version installed),
`digest.py` (wraps the command) and `verify_numbers.py` (compares the numbers in a draft answer
with the report). They use only the standard library and the package.

## Checks added or changed

No check changed what it measures. All 15 got the `investigate` field and a new PATCH version
(`quality.outliers` 3.0.1, `target.leakage` 2.1.1, `target.signal` and `target.learning_curve`
2.0.1, the others 1.0.1).

## Test results

| Environment | Result |
|---|---|
| Python 3.12, newest packages, with slow and network tests | 655 passed in 16 min 49 s, coverage 98% |
| Python 3.10, newest packages | 632 passed |
| Python 3.11, newest packages | 633 passed |
| Python 3.10, oldest allowed packages | 628 passed, 4 skipped. The lint test failed, because ruff isn't installed there |

- `ruff`, `mypy --strict`, `scripts/trace.py`, `scripts/gen_check_docs.py --check` and
  `scripts/sync_skills.py --check` are clean. CI now runs the sync check too.
- The built wheel installs in an empty environment. From there, `surveyor skills list` shows the
  three skills, `skills install --dest` writes the same files as `skills/`, and `check_env.py`
  reports version 0.1.1.

## Calibration

57 of 57 calibration tests pass. The summary changed only in the check versions. No score, grade or
verdict moved.

## Skill evaluation

`evals/skills/` holds 15 scenarios (the spec asks for 12): eleven surveys, two interpretations and
two investigations, on classification and regression data. One has a leaking column, one has an
ambiguous prompt with two possible targets, and one is an Excel workbook with a notes sheet and
title lines above the header. The datasets are generated from fixed seeds, plus Titanic.

Each run is graded automatically:

| Measure | What the grader does |
|---|---|
| Number fidelity | Runs `verify_numbers.py` on the final answer |
| Package used | Finds the report, loads the file it names, and compares fingerprints |
| No cleaning | Reads the preparation log, and compares the surveyed table with the dataset cell by cell |
| Task framing | Compares the task and target in the report, and for the ambiguous prompt checks that a question came first |
| No raw data | Searches the answer and the written files for values that belong to single rows (2,000 customer IDs, for example) |
| File unchanged | Compares the bytes of the person's file before and after |
| Expected content | The verdict, the top check IDs and the column that matters are in the answer |
| Consistency | Same verdict and same top three checks in every run of a scenario |

The graders have their own tests: a faithful run passes, and a run with a changed number, a pasted
customer ID, deduplicated data or a made-up report fails.

**Pilot, 3 scenarios, 1 run each, fresh agents that saw only the installed skills and the prompt:**

| Scenario | Result | Tokens | Time |
|---|---|---|---|
| `churn-leakage` | every grader passed. Answer: NO-GO, names `target.leakage` and the leaking column | 87,103 | 61 s |
| `messy-excel` | every grader passed. Converted the right sheet, logged one `convert-format` step, left the workbook untouched | 83,967 | 67 s |
| `investigate-duplicates` | every grader passed. Found that the copies differ only in the customer ID; every number of its own is labelled exploratory | 84,824 | 68 s |

The pilot also found a flaw in my test data: two of the agents pointed out, unasked, that the
`region` column held plan names. They were right, and the generator is fixed.

**Not run yet:** the other 12 scenarios, the 3 runs of each, the judge, and the trigger prompts.
A full run of the scenarios is about 45 agent runs, so roughly 4 million tokens. The trigger
prompts need the command-line `claude` to be signed in, which it is not on this machine
(`claude -p` answers "Not logged in").

## Titanic against what we know

`surveyor digest` on the Titanic report puts these first:

1. `quality.cardinality`, score 0.00: `ticket`, `cabin` and `home.dest` have too many levels.
2. `target.leakage`, score 0.67: `boat` reaches AUC 0.965 alone. This is the lifeboat number,
   known only after the outcome. It is the known leak in this dataset.
3. `target.sample_sufficiency`, score 0.45: 5.6 rows for each encoded feature.

Dropping `boat` and `body` and comparing the two reports with `surveyor diff`:

```
Same data: no, the rows or columns differ
Verdict: CAUTION -> CAUTION
Grade: C -> B
Overall: 0.78 -> 0.84 (+0.06)
  quality.missing: 0.32 -> 0.66 (+0.34), fail -> warn
  target.leakage: 0.67 -> 1.00 (+0.33), warn -> pass
  target.signal: 1.00 -> 0.96 (-0.04), pass -> pass
```

The leak is gone, and the signal score drops a little, as it should when the answer is no longer
in the data.

## Deviations and decisions

Recorded in `docs/adr/0018-agent-hosts.md`:

- The module `surveyor.tasks` is now `surveyor.task_setup`, because R-09.21 asks for a function
  `surveyor.tasks()`. The module was not public.
- The Codex folders follow Codex's current documentation, not the spec's starting values (see
  Proposals).
- A skill states `Requires data-surveyor ==<version>`, not a range. R-07.7 says "range", and
  SPEC-09 4.2 says the versions always match because the skills ship in the package. The later text
  wins.
- The check pages ship with `surveyor-interpret` next to the concept docs, because the concept docs
  link to them and a skill's links must work inside the skill.
- Installing over a skill of another version is an `OUTPUT_ERROR` that names `--force`.
- `docs/hosts/` checklists (R-09.27) belong to milestone C1 and are not written.

## Proposals

- **0018, Accepted on 2026-12-18 and written into SPEC-09 3.1.1:** change the Codex folders in SPEC-09 4.3 to `~/.agents/skills` and
  `.agents/skills`. The spec marks its own values as unverified, and Codex's documentation no
  longer lists them.
- **0009, still Proposed** from Phase 1 (outliers and whole numbers). Not touched here.

## Known limitations and risks

- **Only Claude Code was run.** Codex and Genie Code are not installed here. Their folders come
  from documentation.
- **The Databricks upload was tested with a stand-in.** The code refuses to continue if the
  workspace turns a script into a notebook, but no test has seen a real workspace.
- **The pilot agents were started from this session,** not through the command line, because the
  command line is not signed in. They saw the skills as files in a folder. Whether an assistant
  picks the right skill from its description alone is what the trigger prompts measure, and those
  have not run.
- **`verify_numbers.py` is a filter, not a proof.** It checks numbers on lines that name a check,
  a category or a word such as "score". A wrong number in a sentence with none of these words gets
  through.
- **The "no raw data" grader looks for exact values.** A paraphrased or shortened value gets
  through.

## Acceptance criteria not met

- SPEC-07 section 7, "S1 delivered and its scenarios pass every gate in 4.6": the gates are not
  measured until the full evaluation runs.

## Questions for the reviewer

1. **How large should the evaluation run be?** Full (15 scenarios × 3 runs, the judge, 80 trigger
   prompts; about 4 million tokens) is what the spec's gates need, and what I recommend. Small
   (15 × 1) costs a third and cannot measure consistency.
2. **Will you sign in the command-line Claude** (`claude`, then `/login`)? The trigger prompts need
   it. Without it I can run the scenarios from this session, as in the pilot, but not the trigger
   prompts.
3. ~~Do you accept proposal 0018 (the Codex folders)?~~ Accepted.
