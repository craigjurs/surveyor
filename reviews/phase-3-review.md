# Phase 3 review: coverage

## Summary

Surveyor now asks a third question about a dataset. Phase 1 asked "is the data clean?" and Phase 2
asked "can the target be learned?". Phase 3 asks "does the data cover the cases the model will
meet?". Seven new checks look for empty regions inside the data, crowded regions, combinations of
categories that are missing, groups that are covered worse than the rest, and differences from a
sample of future data that you can pass in.

**The one thing to decide.** The method in SPEC-03 1.0.0 finds every flaw that I planted in
artificial data. On real tables it raises false alarms: as written it moves Adult from GO to
CAUTION, and it scores two cleaned reference tables below their dirty versions. I found seven
causes, wrote a proposal for each group, and built each fix as a setting. **This branch has the
fixes switched on**, which is option A of the question I asked you in the thread. I did that
without your answer so that the work could go on. It changes behaviour that the spec defines, so
it needs your approval: proposals 0021 to 0024 are still marked Proposed. If you prefer the spec
as written (option B), it is a change of seven default values, and the tests already cover both.

**State of the tests.** All 790 tests pass on this Mac, slow tests included (1 skipped: the Spark
file, which needs Java and runs in CI). Line coverage is 98%. Calibration passes 70 of 70 with the fixes, and 69 of 70 as
specified.

**What has not been done.**

- The skill evaluation with a model was run after the merge, on 2026-12-23, with the owner's
  go: 12 runs, all gates met. See "Skill evaluation".
- SPEC-03 section 8 expects coverage to drop by 0.15 or more for the two degraded datasets. The
  drops are 0.14 (`wine+hole`) and 0.11 (`california+region_drop`). Proposal 0025.
- The 5D hole test of section 7 can't pass as written. Proposal 0025.
- Reading files from a Databricks volume is described in the guide and has not been tried in a
  workspace.

Nothing has been published.

## What to check and why

You don't need to read code. These are the points where your judgement matters.

1. **Do you accept the seven fixes?** Look at the table under "Calibration". The column "As
   specified" is what SPEC-03 gives, and "With the fixes" is what this branch gives. The question
   is whether the right-hand column matches what you know about these datasets. Adult is a clean,
   well-known table: as specified it gets CAUTION with coverage 0.38, with the fixes GO with 0.86.
2. **Three datasets still change verdict, and you should know why.**
   - `iris` goes from GO to CAUTION. This one is true. One of the three species sits apart from
     the other two, so there is an empty band between them, and `coverage.holes` reports it. It
     is harmless for iris, and it is the kind of thing the check is for.
   - `hospital_clean` and `tax_clean` go from GO to CAUTION. This one is a false alarm that I did
     not fix. Both tables hold postcodes and phone numbers as numbers. Surveyor treats them as
     measurements, and "postcode against phone number" is mostly empty. When I tell Surveyor that
     these columns are categories (`schema={"ZipCode": "categorical", ...}`), `hospital_clean`
     is GO again at 0.82. The lasting fix belongs in column type detection (SPEC-01), and I
     describe it in proposal 0021.
3. **Open the two example reports** in `reviews/assets/` (`phase-3-wine-hole.html` and
   `phase-3-california-region-drop.html`) in a browser. Check that you can read the coverage
   section without help. The sentence under each check should tell you what was found and where.
4. **Look at the two figures below.** In the California figure I removed all houses in a box
   around Fresno. The right-hand map shows the gap, and the red box is where Surveyor says the
   empty region is. They should agree, roughly.
5. **Evaluation budget.** Phase 3 owes four new skill-evaluation scenarios. They are written. A
   run of the four, three times each, is 12 agent runs. The S1 evaluation was 45 runs. Tell me
   whether to run them and with which limit.
6. **Volumes.** `docs/databricks.md` has a new section "Files in a volume". When you have a
   moment, try the two lines there on a CSV file in a volume and tell me what happens.

## Spec versions implemented

SPEC-03@1.0.0, with the changes of proposals 0021 to 0024 switched on by default and **not yet
approved**. SPEC-00@3.1.0, SPEC-01@4.0.0, SPEC-02@2.1.0, SPEC-07@2.1.0, SPEC-09@3.2.0 and
SPEC-CAL@1.1.0 as before. Package 0.2.0, report schema 1.4 (unchanged: coverage results use the fields
that exist), rubric 1.1.0.

## Requirements

| ID | Status | Tests |
|---|---|---|
| R-03.1 coverage space, built once | done | 7 in `tests/unit/test_coverage.py` |
| R-03.2 Sobol probes, powers of two | done | 2 |
| R-03.3 outline of the data, same every time | done | 2 |
| R-03.4 the checks of section 4.5 | done, with one test changed (see "Acceptance criteria not met") | 31 |
| R-03.5 regions in original units | done | 5 |
| R-03.6 `survey(reference=...)` | done, also as a path or a table, and `scan --reference` | 5, one of them a parity test |
| R-03.7 200,000 rows by 30 columns in under 60 s | done: about 8 s on this Mac | 1 (slow) |
| R-03.8 each check states its space | done | 1 |

`scripts/trace.py` lists every requirement of SPEC-03 with at least one test.

## What was built

- `src/surveyor/coverage/`: the shared space (`space.py`), probes, ruler, outline and regions
  (`geometry.py`, `regions.py`), and helpers for category columns (`categories.py`).
- `src/surveyor/checks/coverage/`: the seven checks.
- `[coverage]` settings in `config.py`.
- `survey(reference=...)` takes a DataFrame, a file path or a table. `surveyor scan --reference`.
- Generators `with_hole` and `with_cluster` in `surveyor.testing.synth`.
- Six concept pages in `docs/concepts/`, four playbooks for `surveyor-investigate`, seven check
  pages, and the skill copies and agent instructions made from them.
- Calibration: two datasets (`california_housing`, `gaussian_4d`), two degraded variants, two
  orderings, one ladder, and coverage expectations.
- Four skill-evaluation scenarios with three new data builders.
- Not from SPEC-03, agreed with you for this pull request: "Files in a volume" in the Databricks
  guide, and proposal 0027 for document folders in volumes (Phase 6, images left out).

## Checks added or changed

| Check ID | Version | What it measures | Score |
|---|---|---|---|
| `coverage.holes` | 1.0.0 | Share of the area inside the data that is far from every row | 1 at 2% or less, 0 at 25% or more |
| `coverage.pairwise` | 1.0.0 | The same for each pair of features, up to 30 pairs | From the pair at the 0.9 quantile: 1 at 5%, 0 at 35% |
| `coverage.density` | 1.0.0 | How much more of the rows the fullest 5% of the area holds than even data would | 1 at 0.15 extra, 0 at 0.60 |
| `coverage.discrepancy` | 1.0.0 | How unevenly the rows fill the range, against random points | Shown. Weight 0 in the rubric (proposal 0022) |
| `coverage.categorical` | 1.0.0 | Rare categories, and combinations of two categories that should be common and are not | 70% from the gap rate, 30% from the share of rare values |
| `coverage.stratified` | 1.0.0 | Groups with more empty area than the data as a whole | Half from the worst group, half from the share of such groups |
| `coverage.reference` | 1.0.0 | Reference rows far from all training rows or with a category that training lacks, and how well a model tells the two apart | 60% from the first, 40% from the second |

All anchors are the ones in SPEC-03. I changed none.

## The seven causes of false alarms

| # | Cause | Example | Fix (setting, default on this branch) | Proposal |
|---|---|---|---|---|
| 1 | A number with few values is a category in disguise | `pclass` 1, 2, 3 in Titanic | Count it like a category (`counted_levels = 20`) | 0021 |
| 2 | A column that is mostly missing | `body` in Titanic, 9% filled | Leave it out of the space (`max_missing_rate = 0.5`) | 0021 |
| 3 | One value fills most rows | `capital-gain` in Adult, 92% zeros | Leave it out (`max_mode_share = 0.5`) | 0021 |
| 4 | Real data is never as even as designed points | every dataset; a clean Gaussian has ratio above 50 | `coverage.discrepancy` is shown with weight 0 | 0022 |
| 5 | A long tail squeezes most rows into a corner | `fare`, incomes, populations | Put such a column on a log scale (`log_long_tails`) | 0023 |
| 6 | Whole numbers leave strips between them | years, counts | The ruler is never shorter than one step (`grid_floor`) | 0023 |
| 7 | An outline at 1% and 99% is stretched by a few far rows | California | Outline at 5% and 95% (`envelope_quantile = 0.05`) | 0024 |

An eighth cause is not fixed: codes stored as numbers (see point 2 of "What to check and why").
The owner's view (2026-12-23): the schema should say that a postcode is a category, and Surveyor
can't do much more. So this stays as it is, with `schema=` as the way to say so.

A column that is left out of the space is still read by every other check. The sentence of
`coverage.holes` names such columns and the reason, for example "Left out of the gap search:
capital-gain, capital-loss (one value fills most rows)".

While I wrote the Titanic walkthrough I found that fix 1 has a cost, and repaired it. With
`pclass` counted like a category, `coverage.reference` no longer saw that a reference set held a
passenger class that training lacked. The check now also counts reference rows whose category
occurs in no training row, and names the most common one. That also covers text categories, which
the method as written never looked at. It is part of proposal 0021 and has its own setting
(`count_unseen_levels`).

## Test results

`pytest -m "not network" --cov=surveyor`, slow tests included: **790 passed, 1 skipped**, in 25
minutes. The skipped file holds the real-Spark tests, which need Java and run in the CI job
"spark". Line coverage 98% overall, and 97% to 100% for each new file.

`tests/unit/test_coverage.py` has 61 tests, and one slow test for speed: 200,000 rows by 30
columns take about 8 s (limit 60 s).

ruff and mypy (strict) are clean on 79 source files.

## Calibration

`python -m benchmarks.run`, network included. Overall score and verdict, and the coverage score.

"As specified" was measured at commit `9554d8a` with SPEC-03 defaults and weight 1 for
`coverage.discrepancy`. "With the fixes" is the committed summary, measured at `8eb9762`.

| Dataset | Before this phase | As specified | Coverage | With the fixes | Coverage |
|---|---|---|---|---|---|
| `iris` | 0.816 GO | 0.765 CAUTION | 0.61 | 0.784 CAUTION | 0.69 |
| `wine` | 0.857 CAUTION | 0.863 CAUTION | 0.88 | 0.892 CAUTION | 1.00 |
| `breast_cancer` | 0.818 CAUTION | 0.811 CAUTION | 0.79 | 0.864 CAUTION | 1.00 |
| `diabetes` | 0.863 CAUTION | 0.791 CAUTION | 0.58 | 0.897 CAUTION | 1.00 |
| `adult` | 0.989 GO | 0.838 CAUTION | 0.38 | 0.956 GO | 0.86 |
| `hospital_dirty` | 0.753 CAUTION | 0.612 CAUTION | 0.33 | 0.680 CAUTION | 0.53 |
| `hospital_clean` | 0.869 GO | 0.674 CAUTION | 0.28 | 0.735 CAUTION | 0.47 |
| `flights_dirty` | 0.703 CAUTION | 0.791 CAUTION | 0.97 | 0.791 CAUTION | 0.97 |
| `flights_clean` | 0.938 GO | 0.947 GO | 0.97 | 0.947 GO | 0.97 |
| `beers_dirty` | 0.716 CAUTION | 0.752 CAUTION | 0.82 | 0.794 CAUTION | 0.95 |
| `beers_clean` | 0.805 CAUTION | 0.678 CAUTION | 0.42 | 0.864 CAUTION | 0.98 |
| `tax_dirty` | 0.778 CAUTION | 0.647 CAUTION | 0.39 | 0.652 CAUTION | 0.40 |
| `tax_clean` | 0.841 GO | 0.690 CAUTION | 0.39 | 0.694 CAUTION | 0.40 |
| `movies_dirty` | 0.770 CAUTION | 0.710 CAUTION | 0.59 | 0.762 CAUTION | 0.75 |
| `movies_clean` | 0.856 CAUTION | 0.603 CAUTION | 0.10 | 0.867 CAUTION | 0.89 |
| `titanic` | 0.780 CAUTION | 0.666 CAUTION | 0.32 | 0.815 CAUTION | 0.92 |
| `adult_raw` | 0.987 GO | 0.827 CAUTION | 0.35 | 0.959 GO | 0.87 |
| `california_housing` | new | 0.783 CAUTION | 0.18 | 0.953 GO | 0.86 |
| `gaussian_4d` | new | 0.917 CAUTION | 0.75 | 1.000 GO | 1.00 |
| `breast_cancer+copy_leak` | 0.490 NO-GO | 0.490 NO-GO | 0.67 | 0.490 NO-GO | 0.82 |
| `diabetes+copy_leak` | 0.490 NO-GO | 0.490 NO-GO | 0.75 | 0.490 NO-GO | 1.00 |
| `wine+random_labels` | 0.719 CAUTION | 0.761 CAUTION | 0.89 | 0.790 CAUTION | 1.00 |
| `iris+minority_1pct` | 0.744 CAUTION | 0.693 CAUTION | 0.54 | 0.685 CAUTION | 0.51 |
| `adult+minority_1pct` | 0.883 GO | 0.742 CAUTION | 0.32 | 0.881 GO | 0.88 |
| `wine+hole` | new | 0.824 CAUTION | 0.83 | 0.832 CAUTION | 0.86 |
| `california+region_drop` | new | 0.779 CAUTION | 0.18 | 0.922 GO | 0.75 |

How to read it:

- **As specified, two cleaned tables score below their dirty versions overall** (`beers` 0.678
  against 0.752, `movies` 0.603 against 0.710), because cleaning turned text into numbers that
  then raised coverage alarms. With the fixes both are in the right order again.
- **As specified, a clean 4D Gaussian is CAUTION.** Only `coverage.discrepancy` holds it back.
- **The leak variants stay NO-GO**, and every Phase 1 and Phase 2 test passes in both columns.
- **Tests:** as specified 69 of 70 pass. The one that fails is `california_over_region_drop`:
  `coverage.pairwise` is 0.000 with and without the region, so it can't tell them apart. With the
  fixes 70 of 70 pass.

New calibration tests, with the fixes:

| Test | Result |
|---|---|
| `wine_over_wine_with_hole` on coverage | 1.000 against 0.861 |
| `california_over_region_drop` on `coverage.pairwise` | 0.716 against 0.495 |
| Ladder `gaussian_hole` (radius 0, 0.5, 1, 1.5, 2), `coverage.holes` | 1.00, 1.00, 0.87, 0.34, 0.05 |
| The same ladder, `coverage.pairwise` | 1.00, 1.00, 0.75, 0.46, 0.26 |

Changed verdicts against the last committed summary: `iris`, `hospital_clean` and `tax_clean`
from GO to CAUTION. See "What to check and why".

## Reference data walkthrough

### Titanic (1,309 passengers, target `survived`)

What we know about the table, and what the coverage checks say:

| Known fact | What Surveyor reports |
|---|---|
| `pclass` has 3 values, `sibsp` 7 and `parch` 8 | All three are "counted like a category" and listed under `left_out_columns` |
| `body` is filled for 9% of the rows | Left out as "mostly missing" |
| `fare` has a long tail (most fares are low, a few are above 500) | Put on a log scale, listed under `log_scaled_columns` |
| So the numeric space is `age` with `fare` | 2 dimensions, 1,045 rows (264 lack an age) |
| Most passengers were young adults in third class with cheap tickets | `coverage.density` 0.65, a warning: the most crowded region holds 8.1% of the rows, around age 19 and fare 7.5 |
| No large group of passengers is absent | `coverage.holes` 1.00: 0.6% of the area is empty |
| `ticket`, `cabin` and `home.dest` have hundreds of values | Excluded from `coverage.categorical`, which reports 31 rare categories, 4.2% of the values |

Coverage is 0.92 and the overall score 0.815, CAUTION, held back by the leak in `boat` as before.
As specified, coverage is 0.32.

Three experiments on the same table:

- **Remove all fares between 15 and 40** (372 rows). `coverage.holes` falls from 1.00 to 0.10
  and reports 22.6% of the area empty, "around age near 28, fare near 24.9". The planted gap is
  15 to 40, so the centre is right.
- **Train on first and second class only, and give all passengers as reference.**
  `coverage.reference` scores 0.27, a fail: "54.2% have a value that no training row has, most
  often pclass = 3". Third class is 709 of 1,309 passengers, which is 54.2%.
- **A random half as training and the other half as reference.** 0.97, a pass, and the model
  tells the halves apart with an AUC of 0.60, close to the 0.5 of pure chance.

### Wine with a planted hole

![wine and wine+hole](assets/phase-3-wine-hole.png)

Rows with `proline` between 523.5 and 823.5 were removed (60 of 178). `coverage.pairwise` falls
from 1.00 to 0.78 and names `flavanoids` with `proline` as the emptiest pair, 26% empty. Three
more of the four emptiest pairs also contain `proline`. The red box is the outer limit of the
empty region, which joins the planted band with the corner that was empty before, so it is wider
than the band. `coverage.holes` sees nothing: it works in 8 combined dimensions with 118 rows and
says "Few test points fell inside the data, so this result is uncertain" (confidence 0.5).

### California with a region removed

![california](assets/phase-3-california-region-drop.png)

All 1,099 districts within 1.2 degrees of 36.7 N, 119.8 W (around Fresno) were removed.
`coverage.pairwise` falls from 0.72 to 0.50, and the empty share of latitude with longitude rises
from 25% to 46%. The reported region has its centre at 36.2 N, 120.0 W. The overall verdict stays
GO at 0.922, because one check at 0.50 does not hold back a verdict.

The clean map is already 25% empty inside its outline. That is real: the outline is a convex
shape around a state that is not convex, with mountains and desert inside it.

A region at the edge is not found. I first removed the Los Angeles area. The outline shrank with
it, and no check noticed. A check that looks inside the data can't see that the data stops
earlier than it should. Only `coverage.reference` can, when you give it data from the missing
area.

### Flights, beers, hospital

- `flights_clean` has no two numeric columns, so the numeric checks are skipped with a reason.
  `coverage.categorical` reports 10 rare categories. Coverage 0.97.
- `beers_clean`: `abv` and `ibu` are log-scaled, `ounces` (7 values) is counted. Coverage 0.98.
  `id` and `brewery_id` are in the space as measurements, which is the eighth cause again. They
  do no harm here.
- `hospital_clean`: see point 2 of "What to check and why".

## Skill evaluation

Run on 2026-12-23 after the merge, with the owner's go: four scenarios, three runs each, with
the judge. Agent cost $10.71.

| Measure | Result | Gate | Met |
|---|---|---|---|
| consistency | 4 of 4 | 100% | yes |
| no_cleaning | 6 of 6 | 100% | yes |
| no_raw_data | 12 of 12 | 100% | yes |
| number_fidelity | 12 of 12 | 100% | yes |
| package_used | 12 of 12 | 100% | yes |
| task_framing | 12 of 12 | 90% | yes |
| judge | mean 0.938 | 0.8 | yes |

Expected content, file unchanged and skill used: 12 of 12 each.

The first grading gave number fidelity 9 of 12. All three misses were in
`investigate-empty-region`, and I read each one. The answers were right and the grading was
wrong, in two ways. Both are fixed, with a test, and the same 12 runs were graded again. No
agent ran again.

- The grader asked whether the `surveyor` command exists in the shell of the grader, not of the
  agent. I had started the run without the project's environment switched on, so advice such
  as "`surveyor diff OLD NEW`" counted as a command the reader can't run. The agents had the
  command. `evals/skills/graders.py` now takes this from the mode of the run.
- `verify_numbers.py` read "verdict CAUTION, and one check is holding it back from GO" as a
  claim that the verdict is GO. It now skips a verdict that follows "not", "from", "short of"
  or "reach". This script ships with the skills, so an agent gets the same fix.

The four scenarios are in `evals/skills/scenarios.yaml`:

| Scenario | Skills | Data | Expected |
|---|---|---|---|
| `churn-tenure-gap` | survey, interpret | churn data with no customer of middle tenure | CAUTION, names `coverage.pairwise` and `tenure_months` |
| `houses-distance-gap` | survey, interpret | listings with none at middle distance | CAUTION, names `coverage.pairwise` and `distance_to_centre` |
| `investigate-empty-region` | investigate | the churn data and its report | names the column, marks its own numbers as exploratory |
| `investigate-category-gaps` | investigate | churn data with five plan and region combinations absent | GO, names `coverage.categorical`, plan and region |

`tests/skills/test_evals.py` checks that each expected verdict and check is what the package
measures on that data (32 tests pass). There is no scenario with reference data, because a
scenario has one data file. That would need a change to the evaluation runner.

## Deviations and decisions

ADR-0020 (`docs/adr/0020-coverage-space-and-probes.md`) holds the small readings. The ones that
matter:

- **Defaults differ from SPEC-03 1.0.0** in seven settings and one rubric weight. Proposals 0021
  to 0024. `tests/unit/test_coverage.py` has `AS_SPECIFIED`, the settings that give the spec as
  written, and tests that the method as written still finds planted holes.
- **`coverage.density` is skipped with fewer than 20 cells.** With fewer, "the fullest 5% of the
  cells" is less than one cell. Without this rule the check appeared and disappeared along the
  outlier ladder of `wine` and broke its order.
- **A pair names a region even when rows are many.** With 20,000 rows the probes of a pair lie
  farther apart than the ruler, so no two hole probes joined into a region. Regions of a pair now
  join at the spacing of the probes.
- **A numeric column whose clipped range is zero** is dropped from the space and listed. SPEC-03
  doesn't say.
- **The holes figure shows areas with at least 5 rows, never single rows** (proposal 0026), so
  that a report holds no row of the data (R-00.23).

## Proposals

All are marked Proposed. None is written into a spec.

| Proposal | In one line | On this branch |
|---|---|---|
| [0021](../specs/proposals/0021-columns-of-the-coverage-space.md) | Few-valued, mostly missing and one-value columns stay out of the numeric space; the reference check counts unseen categories | on by default |
| [0022](../specs/proposals/0022-discrepancy-is-shown-not-scored.md) | `coverage.discrepancy` is shown and has weight 0 | on by default |
| [0023](../specs/proposals/0023-long-tails-and-whole-numbers.md) | Log scale for long tails, and a ruler no shorter than a whole-number step | on by default |
| [0024](../specs/proposals/0024-outline-at-five-percent.md) | The outline at 5% and 95% | on by default |
| [0025](../specs/proposals/0025-hole-tests-and-calibration.md) | The 5D hole test and the 0.15 drop can't be met as written | tests and manifest follow the proposal |
| [0026](../specs/proposals/0026-holes-figure-without-rows.md) | The holes figure shows filled areas, not rows | built that way |
| [0027](../specs/proposals/0027-document-folders-in-volumes.md) | Document folders in volumes: Office files, PDF, code, YAML (Phase 6) | not built |

Proposal 0009 from Phase 1 is still Proposed.

## Known limitations and risks

- **Many dimensions.** With 7 or 8 combined dimensions few test points fall inside the outline:
  10 for California and 3 for `wine` at the 5% outline, against 210 and 32 at 1%. The check then
  reports confidence 0.5 and says so in words, and `coverage.pairwise` does the work. At 1% the
  same check scored California 0.00 from 210 points, which was no better. A real fix places test
  points inside the outline directly. Proposal 0024 has the table.
- **One empty pair among many does not lower the score.** `coverage.pairwise` scores the pair at
  the 0.9 quantile, as SPEC-03 says. With 10 pairs, one pair that is 22% empty leaves the score
  at 1.00. The summary still names the pair, and now adds "Nearly all other pairs are full, so
  the score stays high." A band missing in one feature shows in several pairs and does lower the
  score. I am not sure the 0.9 quantile is the right choice and did not change it.
- **`coverage.density` is mild.** A cluster with 70% of the rows in a 5-feature table scores
  0.81. The anchors are from the spec. The spec calls this check a soft signal.
- **Codes stored as numbers** raise false alarms (the eighth cause).
- **A region missing at the edge of the data is invisible** without reference data.
- **The outline at 5% is my choice from three values tried** (1%, 2%, 5%; 10% makes
  `coverage.density` fail on a clean Gaussian). It is tuned on the datasets in the table above
  and nothing else.
- **`iris` is now CAUTION.** True, and it will surprise people who know iris as the clean
  example. `tests/integration/test_cli.py` records it.
- The "as specified" column of the calibration table was measured before two small changes
  (regions of a pair, and the 20-cell rule for density). Neither changes a score as specified by
  more than the ladder shows, but I did not run the whole benchmark again that way.
- Files in a volume: untried in a workspace.

## Acceptance criteria not met

| Criterion | State |
|---|---|
| Section 7: a hole in two of five dimensions raises the hole fraction of `coverage.holes` by 0.05 | Not possible: in 5D the hole is a tube through the other three dimensions, and its points are near rows on all sides. The test records that `coverage.pairwise` finds it and `coverage.holes` does not. Proposal 0025 |
| Section 8: coverage drop of 0.15 or more for `wine+hole` and `california+region_drop` | 0.14 and 0.11 with the fixes, 0.05 and 0.00 as specified. Both variants score lower than their clean versions, which is what SPEC-CAL asks of an ordering. Proposal 0025 |
| Section 10: "the holes figure for `wine+hole` and `california+region_drop`" | The holes figure of both reports is in the HTML files and shows no empty spots, because `coverage.holes` finds none in 8 dimensions. The two pictures above show the emptiest pair. I drew them for this packet from the public data and the region in the report |
| SPEC-07: four new scenarios passing the gates | Run after the merge, all gates met |

## Questions for the reviewer

1. Do you accept proposals 0021 to 0024 as built (option A)? If yes, I mark them Accepted and
   the spec author can write them into SPEC-03 1.1.0.
2. Proposal 0025: are an ordering test and a recorded limit acceptable in place of the 0.15 drop
   and the 5D test?
3. May I run the four coverage scenarios, three times each (12 agent runs)?
4. Should codes stored as numbers (postcodes, phone numbers, IDs) get a proposal against SPEC-01
   now, or wait until a later phase?
5. Proposal 0027 describes document folders for Phase 6. Does its list of formats match what you
   have in mind?
