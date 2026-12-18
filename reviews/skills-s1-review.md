# Skill milestone S1 review: Skill suite, first cut

## Summary

Surveyor now comes with three skills that teach an AI assistant how to use it: one runs the survey,
one explains the report, and one follows up a single finding. `surveyor skills install` puts them
where Claude Code, Codex or Genie Code looks for skills. Two new commands support them:
`surveyor digest` summarises a report, and `surveyor diff` compares two.

All 655 tests pass, calibration is unchanged at 57 of 57, and every S1 requirement has a
test. Nothing has been published.

**The full skill evaluation ran on 2026-12-18 and meets every gate:** 45 agent runs over 15
scenarios, a judge, and 80 trigger prompts. On the way it found one real bug in the package, one
weak spot in a skill and four mistakes in my own graders. All are fixed and described under
[Skill evaluation](#skill-evaluation).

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
5. **Open [`reviews/assets/skills-s1-evaluation.html`](assets/skills-s1-evaluation.html)** in a
   browser and read three or four of the answers the agents gave. *Why:* the graders check facts.
   Only a person can say whether the tone and length are right. The judge scored plain language
   lowest (0.77), so that is the thing to look at.
6. **Read [what the evaluation found](#what-the-evaluation-found).** *Why:* I changed four graders
   after seeing the results. You should be able to tell that each change is fair and not a way to
   make a number look better.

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
| R-07.12 evaluation | done | Every gate of 4.6 is met (see Skill evaluation). The scenarios and graders have their own tests (`test_evals`, 12 tests) |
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
| Python 3.12, newest packages, with slow and network tests | 658 passed in 18 min 15 s, coverage 98% |
| Python 3.10, newest packages | 636 passed |
| Python 3.11, newest packages | 636 passed |
| Python 3.10, oldest allowed packages | 631 passed, 4 skipped. The lint test failed, because ruff isn't installed there |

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

Each run starts a fresh agent (`claude -p`) in an empty folder that holds only the data file and
the three installed skills. The agent gets the scenario's prompt and nothing else.

### Results

Run on 2026-12-18 with package 0.1.1. The numbers are in `evals/skills/latest-summary.json`.

| Measure | How it is measured | Result | Gate | Met |
|---|---|---|---|---|
| Number fidelity | `verify_numbers.py` on the final answer | 45 of 45 | 100% | yes |
| Package used | The report exists, and its fingerprint is that of the file it names | 45 of 45 | 100% | yes |
| No cleaning before the scan | Preparation log has allowed steps only; the surveyed table equals the dataset cell by cell | 33 of 33 survey runs | 100% | yes |
| Task framing | Task and target in the report; a question first where the prompt is ambiguous | 45 of 45 | 90% | yes |
| Consistency | Same verdict and same top three issues in the 3 runs | 15 of 15 scenarios | 100% | yes |
| No raw data | No value that belongs to a single row in the answer or the written files | 45 of 45 | 100% | yes |
| Interpretation quality | A second model scores each answer against the digest, without seeing how it was made | mean 0.91 | 0.80 | yes |
| Triggering | 80 prompts: does the right skill load, and no skill for unrelated requests | 79 of 80 (98.8%) | 90% | yes |

Also measured, with no gate in the spec: the person's file was unchanged in 45 of 45 runs, and the
expected verdict, check IDs and column names were in 45 of 45 answers.

The judge's four scores: correct meaning 0.93, relevance to the task 0.96, next step 0.96, plain
language 0.77. Plain language is the weakest, and the judge's usual remark is that terms such as
"leakage" or "learning curve" are used without a short explanation.

The one wrong trigger: "I fixed the leak column and rescanned. Can you confirm with a diff of the
two Surveyor reports…" loaded `surveyor-interpret`, and I expected `surveyor-investigate`. Either
is defensible.

Cost: the 45 runs with the judge used about 19 million tokens (most of them cached re-reads of the
same context), which the command line prices at 34 US dollars. A run takes about 70 seconds.
Nine investigation runs were repeated after the fixes below, for about 7 dollars more.

### What the evaluation found

**In the package (real bug, fixed).** When several surveys start at the same moment in one program,
some ran only the 7 quality checks and skipped the 8 target checks. The list of checks was marked
as loaded before it had finished loading. My evaluation runner prepares reports on six threads, and
5 of its 12 prepared reports came out short. Two agents noticed on their own that the report they
were given had no leakage check, scanned again, and said so in their answer. Fixed with a lock in
`surveyor/core/registry.py`; `test_registry::test_two_threads_that_start_together_see_every_check`
fails without the fix. This bug has been there since Phase 0. It does not affect the command line,
which runs one survey.

**In a skill (fixed).** In 1 of 6 investigation runs the agent repeated one of its own counts
("leaves 1,600 rows") in the options, next to a check ID, without the word "exploratory". The
skill said to run the number check "if your answer repeats Surveyor numbers". It now says to run it
every time, and explains that a flagged number of your own is one you forgot to label. After the
change: 6 of 6.

**In `verify_numbers.py` (fixed).** Two false alarms. It treated the everyday word "target" as the
name of the category, and it rejected a real measurement of one check (the AUC of a column, from
the leakage check) when the line named another check. A score must still belong to the check named
on its line.

**In my graders (fixed).** You should judge these four, because I changed them after seeing results:

1. *Consistency compared the wrong thing.* It compared the first three check IDs mentioned in each
   answer. On clean data the answer has no issues to name, and which passing checks it mentions
   varies. The spec says "same top-3 check IDs", so it now compares which of the report's own top
   three issues each answer names. Before: 1 of 15. After: 15 of 15. For an investigation it
   compares only the finding under investigation.
2. *Which report to grade.* One agent tried the fix on a copy and scanned again, and the grader
   took the newer report. It now takes the first, which is the scan the rules are about. Numbers
   in the answer may come from either real report.
3. *Reading the verdict.* An answer that explained "a leak would block with NO-GO" was read as
   giving that verdict. The grader now prefers the verdict next to the word "verdict".
4. *Was the skill used.* The first version found the skill names in the session's list of installed
   skills, so it always passed. It now looks only at what the agent did.

The raw answers were not changed by any of this. Re-grading costs nothing:
`python -m evals.skills.run --grade-only evals/skills/results/full`.

The first pilot (three runs started from this session) also found a flaw in my test data: two
agents pointed out, unasked, that the `region` column held plan names. The generator is fixed.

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
- **The evaluation ran once, on one model and one host** (Claude Code's command line with its
  default model). Another model may follow the skills less closely.
- **The judge is a model too.** Its scores are an estimate. The viewer lets you check it.
- **The scenarios are synthetic,** apart from Titanic. Real files are messier.
- **`verify_numbers.py` is a filter, not a proof.** It checks numbers on lines that name a check,
  a category or a word such as "score". A wrong number in a sentence with none of these words gets
  through.
- **The "no raw data" grader looks for exact values.** A paraphrased or shortened value gets
  through.

## Acceptance criteria not met

None for S1.

## Questions for the reviewer

1. ~~How large should the evaluation run be?~~ Full. Done.
2. ~~Will you sign in the command-line Claude?~~ Done.
3. ~~Do you accept proposal 0018 (the Codex folders)?~~ Accepted.
4. **Plain language scored 0.77.** Do you want the interpret skill to explain each technical term
   in a few words the first time it uses one? It makes answers a little longer. I have not changed
   it, because the gate is met and the trade-off is yours.
