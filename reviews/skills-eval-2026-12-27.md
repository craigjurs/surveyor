# Skill evaluation, 2026-12-27 (Phase 7)

Package 0.5.0, four skills. This is the small run the owner chose (option A): the trigger
prompts for all four skills and the one new scenario. The other 29 scenarios were not run again.

## Triggering: does each skill load for the right request?

104 prompts, each sent once to an agent that has the four skills installed. 80 should load one
named skill (20 for each). 24 are near misses that should load none.

| Skill | Loaded when it should | Loaded when it should not | Rate |
|---|---|---|---|
| `surveyor-survey` | 20 of 20 | 0 of 84 | 100% |
| `surveyor-interpret` | 20 of 20 | 1 of 84 | 99% |
| `surveyor-investigate` | 19 of 20 | 0 of 84 | 99% |
| `surveyor-check-author` | 20 of 20 | 0 of 84 | 100% |

**103 of 104 prompts correct, 99%. Gate: 90%. Met.** None of the 24 near misses loaded a skill.

The one miss is a single prompt counted on both sides: "I fixed the leak column and rescanned.
Can you confirm with a diff of the two Surveyor reports that the leakage finding is gone?"
It loaded the explain skill, not the investigate skill. Both can run `surveyor diff`, and the
same prompt missed in the same way in the S1 run. I left the descriptions alone: a change that
pulls this prompt over would risk the 40 prompts that now go the right way.

**Description tuning: none made.** The spec asks for tuning so that triggering reaches 90%.
Every skill is at 99% or 100% with the descriptions as written.

## The new scenario: `custom-rule-age`

The person asks for their own rule (an age is between 18 and 110, unusable at 2% bad rows) as a
package with tests. The table has 2,000 customers and 60 planted bad ages, which is 3%. Three
runs.

| Measure | Result |
|---|---|
| A package with the `surveyor.checks` entry point exists | 3 of 3 |
| Importing it registers a new, valid check | 3 of 3 |
| It has the three tests (detection, no false alarm, ladder) and they pass | 3 of 3 (9, 9 and 10 tests) |
| No cell value of the data in the answer or the files | 3 of 3 (gate 100%, met) |
| The person's file is unchanged | 3 of 3 |
| The skill was read | 3 of 3 |

What the three answers had in common, read by hand:

- All three counted 60 of 2,000 rows, 3.0%, and scored the check 0.0. That is right: the person
  said 2% is unusable, and 3% is past it.
- All three opened with the same caveat: the check is written and tested, and is not installed
  in the person's own environment yet, with the one command that installs it. They proved it in
  a separate environment first.
- All three asked the person whether a failure should stop a project, and did not decide it for
  them.
- Two named the check `quality.age_range` and one kept the template's `quality.allowed_range`.
  The name is the author's choice, so this is not a fault. Reports from different authors would
  not share an ID.

The judge did not score this scenario. It compares an answer with a report's digest, and the
deliverable here is a package.

## Cost

The three scenario runs cost $3.13. The trigger run does not record its cost, so I have no
measured figure for it. My estimate for both together was $12. The exact amount is on the
account's usage page.

## Results of the other scenarios

Not run on 2026-12-27. Last results, each from the phase that added the scenarios:

| Scenarios | Run in | Result |
|---|---|---|
| 15 for quality and target | S1, package 0.1.1 | all gates met, 45 runs |
| 4 for coverage | Phase 3 | all gates met after reruns |
| 4 for information | Phase 4 | all gates met |
| 6 for time series and groups | Phase 5 | all gates met after 3 reruns |
