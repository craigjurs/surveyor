# Skill evaluation, 2026-12-27 (Phase 7)

Package 0.5.0. This is the small run the owner chose (option A): the trigger prompts and one
new scenario. The other 29 scenarios were not run again.

**Read this first.** The run was made while a fourth skill, `surveyor-check-author`, was part of
the branch. The owner removed that skill on 2026-12-28 (proposal 0053). Its 20 trigger prompts,
4 near misses and its scenario were removed with it. The figures below for the three skills that
remain come from that run, with the fourth skill installed beside them. They were not measured
again without it.

## Triggering: does each skill load for the right request?

The run had 104 prompts. 80 of them remain: 60 that should load one named skill (20 for each)
and 20 near misses that should load none. Each was sent once.

| Skill | Loaded when it should | Loaded when it should not |
|---|---|---|
| `surveyor-survey` | 20 of 20 | 0 |
| `surveyor-interpret` | 20 of 20 | 1 |
| `surveyor-investigate` | 19 of 20 | 0 |

**79 of the 80 remaining prompts correct, 99%. Gate: 90%. Met.** No near miss loaded a skill.
(With the removed skill counted, the run was 103 of 104.)

The one miss: "I fixed the leak column and rescanned. Can you confirm with a diff of the two
Surveyor reports that the leakage finding is gone?" It loaded the explain skill, not the
investigate skill. Both can run `surveyor diff`, and the same prompt missed in the same way in
the S1 run. I left the descriptions alone: a change that pulls this prompt over would risk the
prompts that now go the right way.

**Description tuning: none made.** The spec asks for tuning so that triggering reaches 90%.
Every skill is above that with the descriptions as written.

## The removed skill

Its scenario ran three times and passed its graders each time. Those results are not listed,
because the skill is not in the package.

## Cost

The three scenario runs of the removed skill cost $3.13. The trigger run does not record its
cost, so I have no measured figure for it. My estimate for both together was $12. The exact
amount is on the account's usage page.

## Results of the other scenarios

Not run on 2026-12-27. Last results, each from the phase that added the scenarios:

| Scenarios | Run in | Result |
|---|---|---|
| 15 for quality and target | S1, package 0.1.1 | all gates met, 45 runs |
| 4 for coverage | Phase 3 | all gates met after reruns |
| 4 for information | Phase 4 | all gates met |
| 6 for time series and groups | Phase 5 | all gates met after 3 reruns |
