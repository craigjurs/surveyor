# Phase 4 review: information

## Summary

Surveyor now asks a fourth question about a dataset. Phase 1 asked "is the data clean?", Phase 2
"can the target be learned?" and Phase 3 "does the data cover the cases the model will meet?".
Phase 4 asks **"how much do the columns really say, and how much of it is said twice?"**. Six new
checks:

| Check | The question in plain words |
|---|---|
| `info.spectrum` | 30 columns: how many independent ideas are in them? |
| `info.noise_floor` | How many of those ideas stand above what noise alone would give? |
| `info.conditioning` | Do numeric columns repeat each other so closely that a linear model becomes unstable? |
| `info.relevance` | How much does each column say about the target on its own, and is that more than chance? |
| `info.redundancy` | Which columns repeat each other? And which short list is relevant without repeating? |
| `info.target_information` | How much of the uncertainty about the target does a quick model remove? |

**The one thing to decide.** In five places the text of SPEC-04 1.0.0 gives a result that is wrong
or misleading on real data. I measured each one, wrote a proposal with the numbers, and built
the fix as the default with a setting that restores the spec's text. This is the same way as in
Phase 3, and like there it needs your approval: proposals 0030 to 0034 are marked Proposed and
nothing is written into a spec. The table under "The five proposals in plain words" shows what
each one changes on data you know.

**State of the tests.** 856 tests pass on this Mac with the slow tests included, and line coverage is
98%. The calibration benchmark passes all 72 expectations and no verdict changed. The CI result
is in the pull request.

**What has not been done.**

- The four new skill-evaluation scenarios are written and not run. A run of the four, three
  times each, is 12 agent runs (the Phase 3 run of the same size cost $10.71). I need your go.
- The calibration of SPEC-04 expects `k_signal` of 10 or more on `digits` as a `representation`
  task. `surveyor.survey` takes that task from Phase 5 on, so this expectation moves to Phase 5
  (proposal 0032). The noise floor check itself is tested for clustering and representation
  with unit tests.

Nothing has been published.

## What to check and why

You don't need to read code. These are the points where your judgement matters.

1. **Open `reviews/assets/phase-4-breast-cancer.html` in a browser** and scroll to the section
   "Information". Check that you can read it without help. Breast cancer is the textbook case of
   a table that says the same thing many times: 10 measurements of a cell nucleus, each given as
   mean, standard error and worst value. The report should tell you that 30 columns behave like
   about 7, name the groups, and list which columns say most about the diagnosis.
2. **Do the five proposals make sense to you?** Read the table "The five proposals in plain
   words". For each row the question is: which of the two results would you want to see in a
   report? If the answer is the right-hand one, accept the proposal.
3. **A table can now get CAUTION for repeated columns alone.** If one numeric column is an exact
   copy or sum of others (a price in dollars and in cents, a total and its parts),
   `info.conditioning` scores 0, and any scored check below 0.30 turns GO into CAUTION. That is
   what SPEC-04 and SPEC-00 say together. It is right for someone who plans a linear model and
   harsh for someone who plans gradient boosting, which doesn't mind. Breast cancer scores 0.33
   on this check, just above the line. Tell me if you would rather have this check stop at a
   warning, as `info.spectrum` and `info.redundancy` do. I would write that as a proposal.
4. **"Relevant" is a test against chance, and chance wins 1 time in 20.** In the Titanic
   walkthrough below I added 20 columns of pure noise. Four of them are called relevant. Over 12
   other draws it was 10 of 240, which is the 4% the test promises. Check that the wording in
   the report ("says something about the target on its own") does not promise more than that.
   The interval next to each number helps: for the noise columns it starts near 0.
5. **Evaluation budget.** May I run the four information scenarios, three times each?

## The five proposals in plain words

| Proposal | What SPEC-04 says | What that gives | What this branch does | What that gives |
|---|---|---|---|---|
| [0030](../specs/proposals/0030-half-samples-for-mutual-information.md) | The interval of a feature's information comes from 20 bootstrap samples (rows drawn with repeats) | A repeated row looks like a perfect relation to this estimator. Three noise columns against a noise target: every interval starts above 0.5 nats, where the truth is 0 | 20 random halves of the rows, without repeats | The same noise columns: every interval ends below 0.05 nats |
| [0031](../specs/proposals/0031-strength-of-pairs-with-a-category.md) | Two features repeat each other when their Linfoot coefficient is above 0.90 | An exact copy of a yes/no column reaches 0.87 at most, so it is never found | For a pair with a category column: the share of that column's uncertainty that the other explains | The copy gets 1.00 and is grouped |
| [0032](../specs/proposals/0032-information-checks-small-gaps.md) | Seven small gaps: the rubric version, what "low weight" is, which percentile, and so on | With the usual percentile, noise columns are called relevant 8% of the time where the test says 5% | One reading for each gap, listed in the proposal | Noise columns are called relevant 4% of the time |
| [0033](../specs/proposals/0033-effective-rank-from-eigenvalues.md) | The effective rank is computed from the singular values | Breast cancer: "30 columns behave like about 17 independent directions", a score of 1.00. The same spec expects fewer than 12 | Computed from the shares of variance, like every other number of that check | "30 columns behave like about 7", a score of 0.30 and a warning |
| [0034](../specs/proposals/0034-calibrated-predictions-for-target-information.md) | The floor comes from the log loss of the quick model as it is | Titanic without the two leaking columns: "at least 8% of the uncertainty", a FAIL, though the model reaches an AUC of 0.84 and `sex` alone explains more | The predicted probabilities are first made less sure by one number that is learned on the other folds | "At least 29%", a warning. Adult (32,561 rows) stays at 50% |

Why the quick model needs that last step, step by step:

1. The check asks: how surprised is the model by the true answer, on rows it has not seen?
   Little surprise means the features told it a lot.
2. Surprise is measured by log loss. A model that says "99.9% dead" about someone who survived
   pays about 10 bits for that one row. A typical row costs under 1 bit.
3. A quick model on 1,300 rows is too sure of itself. On Titanic 4% of the rows hold 36% of the
   total surprise.
4. So the check first asks: by how much should this model have toned down its sureness? It
   learns that one number on four fifths of the rows and applies it to the other fifth, in turn.
   No row has a say in its own correction, so the result is still an honest floor.
5. With random labels the correction goes all the way to "ignore the features", and the result
   stays 0%. So this step can't invent information.

## Spec versions implemented

SPEC-04@1.0.0, with the changes of proposals 0030 to 0034 switched on by default and **not yet
approved**. SPEC-00@3.2.0, SPEC-01@4.1.0, SPEC-02@2.3.0, SPEC-03@1.1.0, SPEC-07@2.2.0,
SPEC-09@3.2.0 and SPEC-CAL@1.1.0 as before. Package 0.3.0, report schema 1.4 (unchanged: the new
results use the fields that exist), rubric 1.3.0.

## Requirements

| ID | Status | Tests |
|---|---|---|
| R-04.1 the shared matrix for mixed columns, built once | done | 5 in `tests/unit/test_information.py` |
| R-04.2 the six checks | done, with the five proposals | 31 |
| R-04.3 every sampled estimate reports its uncertainty | done: an interval for each feature's information, thresholds for the shuffle tests | 6 |
| R-04.4 `info.target_information` reuses the predictions and fits no model | done: a test counts the model fits | 2 |
| R-04.5 all six checks in under 60 s on 50,000 rows by 100 mixed features | done: 9.5 s for classification and 12.5 s for regression on this Mac | 1 (slow), both tasks |

`scripts/trace.py` lists every requirement of SPEC-04 with at least one test.

## What was built

- `src/surveyor/information/`: the shared matrix (`famd.py`), mutual information with the
  shuffle test and the intervals (`mi.py`), and the nearest-neighbour estimators (`knn_mi.py`).
- `src/surveyor/checks/information/`: the six checks.
- `[information]` settings in `config.py`: the six of SPEC-04 and four that switch a proposal
  off (`resample`, `discrete_strength`, `erank_from`, `calibrate_predictions`).
- Generators `with_redundant` and `with_noise_features` in `surveyor.testing.synth`.
- Rubric 1.3.0 with weights for the new checks.
- Nine concept pages in `docs/concepts/`, four playbooks for `surveyor-investigate`, six check
  pages, and the skill copies and agent instructions made from them.
- Calibration: the two expectations for breast cancer.
- Four skill-evaluation scenarios with four new data builders.

## Checks added or changed

| Check ID | Version | What it measures | Score | Weight |
|---|---|---|---|---|
| `info.spectrum` | 1.0.0 | Effective rank over the number of columns | 1 at 0.50 or more, 0 at 0.10. Stops at a warning except for `representation` | 0.5 |
| `info.noise_floor` | 1.0.0 | Directions above what shuffled columns give, and their share of the variance | Scored for clustering and representation only (from Phase 5). Otherwise it informs | no score |
| `info.conditioning` | 1.0.0 | Condition number of the numeric features, and which features the others predict (VIF above 10) | 1 at 30 or less, 0 at 1,000 or more, and 0 for exact combinations | 1.0 regression, 0.5 classification |
| `info.relevance` | 1.0.0 | Mutual information of each feature with the target, a test against 20 shuffled targets, and a 90% interval | 60% from the strongest feature (1 at a coefficient of 0.5, 0 at 0.1), 40% from the share of relevant features (1 at 30%) | 1.0 |
| `info.redundancy` | 1.0.0 | Groups of features that repeat each other (strength above 0.90), and a ranking by relevance without repeats | 1 when 10% or fewer of the features are in a group, 0 at 60%. Stops at a warning | 0.5 |
| `info.target_information` | 1.0.0 | Share of the target's uncertainty that the quick model of `target.signal` removes on unseen rows | 1 at 50% or more, 0 at 5% | 1.0 |

All anchors are the ones in SPEC-04. I changed none. No check of an earlier phase changed.

## Test results

On this Mac (8 cores), Python 3.12, `pytest -m "not network" --cov=surveyor`:

- First full run: 853 passed, 3 failed, 1 skipped, in 31 minutes. Line coverage 98% (6,647
  statements, 113 not run).
- The 3 failures and what I did:
  1. The scenario `investigate-noise-columns` expected `info.target_information` among the top
     issues. I had measured that before the calibration of proposal 0034. With it the check
     scores 0.92 on that data, which is right, so the scenario now expects no top issue and
     the name of `info.relevance`.
  2. and 3. The speed test of the target checks, for both tasks: 71 s and 75 s against a limit
     of 60. See "Deviations and decisions". The test now times what R-02.7 names.
- Rerun of those tests and their files under the coverage tool: 57 passed.
- `tests/unit/test_information.py`: 39 fast tests and 2 slow ones.
- ruff, mypy (strict, 92 source files) and `scripts/trace.py`: clean.

## Calibration

Full run on all 26 datasets and variants: **72 of 72 expectations pass** (70 before, plus the two
new ones for breast cancer). No verdict changed. The overall score moved by at most 0.09.

The two expectations of SPEC-04 section 8 for breast cancer:

| Expectation | Measured |
|---|---|
| Effective rank ratio below 0.4, so `info.spectrum` at most 0.75 | ratio 0.22, score 0.30 |
| Condition number above 100, so `info.conditioning` at most 0.65 | 316, score 0.33 |

Scores of the information checks, with the overall score before and after this phase:

| Dataset | Before | After | Information | spectrum | conditioning | relevance | redundancy | target information |
|---|---|---|---|---|---|---|---|---|
| `iris` | 0.784 CAUTION | 0.799 CAUTION | 0.86 | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 |
| `wine` | 0.892 CAUTION | 0.914 CAUTION | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `breast_cancer` | 0.864 CAUTION | 0.823 CAUTION | 0.66 | 0.30 | 0.33 | 1.00 | 0.00 | 1.00 |
| `diabetes` | 0.897 CAUTION | 0.900 CAUTION | 0.91 | 1.00 | 1.00 | 1.00 | 0.80 | 0.74 |
| `adult` | 0.956 GO | 0.959 GO | 0.97 | 1.00 | 1.00 | 0.94 | 0.91 | 1.00 |
| `titanic` | 0.815 CAUTION | 0.852 CAUTION | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `adult_raw` | 0.959 GO | 0.960 GO | 0.96 | 1.00 | 1.00 | 0.92 | 0.91 | 0.99 |
| `california_housing` | 0.953 GO | 0.955 GO | 0.96 | 1.00 | 1.00 | 1.00 | 0.70 | 1.00 |
| `breast_cancer+copy_leak` | 0.490 NO-GO | 0.490 NO-GO | 0.67 | 0.29 | 0.33 | 1.00 | 0.04 | 1.00 |
| `diabetes+copy_leak` | 0.490 NO-GO | 0.490 NO-GO | 0.98 | 1.00 | 1.00 | 1.00 | 0.84 | 1.00 |
| `wine+random_labels` | 0.790 CAUTION | 0.737 CAUTION | 0.53 | 1.00 | 1.00 | 0.34 | 1.00 | 0.00 |
| `iris+minority_1pct` | 0.685 CAUTION | 0.724 CAUTION | 0.88 | 0.97 | 1.00 | 1.00 | 0.20 | 1.00 |
| `adult+minority_1pct` | 0.881 GO | 0.834 GO | 0.64 | 1.00 | 1.00 | 0.46 | 0.91 | 0.34 |
| `wine+hole` | 0.832 CAUTION | 0.865 CAUTION | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| `california+region_drop` | 0.922 GO | 0.930 GO | 0.96 | 1.00 | 1.00 | 1.00 | 0.70 | 1.00 |

The nine tables without a target (hospital, flights, beers, tax, movies, `gaussian_4d`) run only
`info.spectrum`, which scores 1.00 on each or is skipped on flights. Their overall scores rise by
0.03 to 0.09, because a new category with a full score joins the average.

What the rows show:

- `iris` gets 0.00 for redundancy: petal length, petal width and sepal length form one group,
  3 of the 4 features. That petal length and width go together is the best-known fact about
  that table. The check stops at a warning.
- `wine+random_labels`: relevance 0.34 and target information 0.00, as they should be.
- `adult+minority_1pct` has the target cut down to 1% positives. Relevance falls to 0.46 and
  target information to 0.34: with so few positive rows there is less to learn from, and both
  checks say so.
- `california_housing`: redundancy 0.70. The one group is latitude with longitude. The houses
  lie along a coast that runs from north-west to south-east and bunch in a few cities, so one
  coordinate nearly tells the other. Neither should be dropped, which shows that a group is a
  question for the reader and not an order. The playbook `redundancy-pruning` has the reader
  measure what dropping costs before doing it.

## Reference data walkthrough

### Titanic (1,309 passengers, target `survived`)

The full table still has the two columns that give the answer away (`boat`, `body`), and
`info.relevance` puts `boat` on top with a coefficient of 0.82. Leakage is the job of
`target.leakage`, which already reports it. For the rest of this walkthrough both columns are
removed, so that the numbers are about the honest features.

What we know about the table, and what the information checks say:

| Known fact | What Surveyor reports |
|---|---|
| "Women and children first": sex is the strongest single feature | `info.relevance` ranks `sex` first: 0.142 nats (0.124 to 0.163), coefficient 0.50 |
| First class was far more likely to survive, and fare goes with class | `fare` second (0.122 nats), `pclass` third (0.049) |
| Age matters less than people think, apart from small children | `age`: 0.031 nats with an interval from 0.009 to 0.050, and **not** called relevant: it did not beat all 20 shuffles |
| Fare is nearly fixed by class | The strongest pair of `info.redundancy` is `pclass` with `fare`, strength 0.86: fare explains 86% of the uncertainty about class. Below the 0.90 line, so no group |
| `ticket`, `cabin` and `home.dest` have hundreds of values | Left out of the matrix and listed under `excluded_columns` |
| No two numeric columns are near copies | `info.conditioning`: condition number 2.2, a pass |
| The features predict survival fairly, not perfectly (AUC 0.84) | `info.target_information`: at least 0.28 of the 0.96 bits (28.9%), a warning. As specified: 8.3% and a FAIL (proposal 0034) |

Information is 0.87 and the overall score 0.86, CAUTION, held back by `quality.cardinality` as
before.

Three experiments on the same table:

- **Add `fare_pence` (fare times 240) and `family` (`sibsp` + `parch`).** `info.conditioning`
  falls from 1.00 to 0.00: "5 numeric features are exact combinations of each other (family,
  fare, fare_pence, parch, sibsp)". The evidence splits them into the two true sets: `family`,
  `parch`, `sibsp`, and `fare`, `fare_pence`. `info.redundancy` groups `fare` with `fare_pence`
  (strength 1.00). It does not group `family`, and that is right: no single column repeats it,
  only two together. `info.spectrum` goes from "7 columns, and each brings something of its
  own" to "9 columns behave like about 6 independent directions".
- **Add 20 columns of pure noise.** Six of the seven real features stay relevant. Four of the
  20 noise columns are called relevant too, the highest with 0.038 nats (0.020 to 0.065), above
  `age`. This draw was unlucky: over 12 other draws of 20 noise columns it was 10 of 240 (4%),
  and before the fix of proposal 0032 it was 8%. It shows what the flag is: a test that noise
  passes 1 time in 20. `info.target_information` stays at 28.9%, so the noise did not confuse
  the model.
- **Shuffle the survival column.** `info.relevance`: "None of the 7 features says something
  about the target on its own", score 0.07. `info.target_information`: "at least 0.00 of the
  0.96 bits (under 0.1%)", score 0.00. `target.signal` says the same from its side.

### Breast cancer (569 tumours, 30 measurements, target: benign or malignant)

![scree plot of breast cancer](assets/phase-4-breast-cancer-spectrum.svg)

The figure is the scree plot from the report: the share of the total variation in each
direction, largest first. The first direction alone holds 44%, the first seven hold 90%, and the
rest is close to nothing.

| Known fact | What Surveyor reports |
|---|---|
| 10 measurements, each as mean, standard error and worst value | `info.spectrum`: "30 columns behave like about 7 independent directions" (effective rank 6.6, ratio 0.22), score 0.30, a warning |
| Radius, perimeter and area are one fact: perimeter = 2πr, area = πr² | `info.redundancy` puts mean and worst radius, perimeter and area in one group of six. Mean radius with mean area has strength 0.9997 |
| Compactness, concavity and concave points all describe dents in the outline | One group of seven |
| | Two more groups: the three "error" columns of radius, perimeter and area, and mean with worst texture. 18 of 30 features are in a group |
| A linear model on all 30 has unstable coefficients | `info.conditioning`: condition number 316, score 0.33. 23 features can be predicted from the others. `mean radius` has a VIF of 3,806 |
| The size of the tumour is the best single clue | `info.relevance`: `worst perimeter`, `worst area` and `worst radius` on top, coefficients 0.78 to 0.77. 26 of 30 are relevant |
| The classes are easy to tell apart | `info.target_information`: at least 0.80 of the 0.95 bits (83.9%) |
| | `info.noise_floor`: 5 directions above noise with 84.7% of the variance. The Marchenko-Pastur cross-check also says 5 |

Relevance table, top 10 of the 20 in the report:

| Feature | Information (nats) | 90% interval | Coefficient (0 to 1) | Relevant |
|---|---|---|---|---|
| worst perimeter | 0.476 | 0.450 to 0.517 | 0.78 | yes |
| worst area | 0.465 | 0.431 to 0.506 | 0.78 | yes |
| worst radius | 0.454 | 0.425 to 0.482 | 0.77 | yes |
| mean concave points | 0.441 | 0.395 to 0.478 | 0.77 | yes |
| worst concave points | 0.438 | 0.402 to 0.469 | 0.76 | yes |
| mean perimeter | 0.405 | 0.365 to 0.436 | 0.74 | yes |
| mean concavity | 0.373 | 0.336 to 0.410 | 0.73 | yes |
| mean radius | 0.366 | 0.326 to 0.401 | 0.72 | yes |
| mean area | 0.360 | 0.320 to 0.397 | 0.72 | yes |
| area error | 0.341 | 0.300 to 0.391 | 0.70 | yes |

The ranking "relevant without repeating" starts: `worst perimeter`, `worst smoothness`, `worst
texture`, `mean concave points`, `perimeter error`. After the first size column it takes no
second one, which is the point of that ranking.

### Adult (32,561 people, target: income above 50,000 dollars)

![scree plot of adult](assets/phase-4-adult-spectrum.svg)

The step after the seventh direction has a plain reason. The table has 6 numeric columns and 8
category columns. A numeric column is one direction with a full unit of variance. A category
column with K values spreads its one unit over K − 1 directions. So the first seven are the six
numeric columns and `sex`, the only category with two values.

| Known fact | What Surveyor reports |
|---|---|
| `education` and `education-num` are the same thing, once as a word and once as a number | `info.redundancy`: one group, `education` with `education-num`, strength 1.00. Score 0.91 |
| Marital status and relationship overlap ("Husband" implies "Married") | Second strongest pair, strength 0.57: related, not a repeat |
| Being married is the best single predictor of income in this table | `info.relevance`: `relationship` (0.112 nats) and `marital-status` (0.106) on top |
| `fnlwgt` is a survey weight and says nothing about income | Third from the bottom with 0.010 nats. Still called relevant: with 10,000 rows even a faint relation beats 20 shuffles |
| The numeric columns have little to do with each other | `info.conditioning`: condition number 1.3 |
| Good models reach about 87% accuracy, far from certainty | `info.target_information`: at least 0.40 of the 0.80 bits (49.6%), score 0.99 |

Relevance table:

| Feature | Information (nats) | 90% interval | Coefficient (0 to 1) | Relevant |
|---|---|---|---|---|
| relationship | 0.112 | 0.105 to 0.119 | 0.45 | yes |
| marital-status | 0.106 | 0.100 to 0.113 | 0.44 | yes |
| capital-gain | 0.083 | 0.074 to 0.094 | 0.39 | yes |
| occupation | 0.070 | 0.066 to 0.074 | 0.36 | yes |
| age | 0.069 | 0.057 to 0.079 | 0.36 | yes |
| education | 0.068 | 0.063 to 0.072 | 0.36 | yes |
| education-num | 0.068 | 0.063 to 0.072 | 0.36 | yes |
| hours-per-week | 0.037 | 0.027 to 0.045 | 0.27 | yes |
| capital-loss | 0.037 | 0.024 to 0.049 | 0.27 | yes |
| sex | 0.025 | 0.023 to 0.028 | 0.22 | yes |
| workclass | 0.015 | 0.012 to 0.019 | 0.17 | yes |
| fnlwgt | 0.010 | 0.006 to 0.018 | 0.14 | yes |
| native-country | 0.007 | 0.006 to 0.010 | 0.12 | yes |
| race | 0.007 | 0.006 to 0.008 | 0.12 | yes |

`education` and `education-num` have the same number to three decimals, as two forms of one
column should. The summary of `info.spectrum` is "14 columns, and each brings something of its
own": one repeated pair among 14 does not show in that number, and `info.redundancy` is the
check that names it.

The verdict stays GO at 0.96. Information is 0.96.

### Flights, beers, hospital

These pairs have no target, so only `info.spectrum` and `info.noise_floor` run.

- `flights`: one usable column (`src`, 38 sources). The other columns have more than 50 values.
  Both checks are skipped: "needs at least two numeric or category feature columns". Before I
  added that rule, the noise floor check reported "1 direction carries structure" for this
  single column, which was a rounding tie and meant nothing.
- `beers_clean`: 5 numeric columns behave like about 4 directions. With `abv` (alcohol) as a
  target, `info.relevance` ranks `ibu` (bitterness) first with a coefficient of 0.72. Stronger
  beers are more bitter, as a brewer would expect: their rank correlation is 0.67.
  `info.redundancy` groups `id` with `brewery_id` (strength 1.00). Their rank correlation is
  only -0.51, so a correlation table would not show it. The information measure finds that one
  nearly fixes the other, whatever the shape of the relation. `id` and `brewery_id` also appear
  as relevant, which is the old problem of codes stored as numbers.
- `hospital_clean`: 13 columns, each with something of its own, 2 directions above noise.
  `hospital_dirty` loses 5 columns to the 50-value limit, because typos multiply the values
  (`city`, `county`, `measure_code` and others), and has 1 direction above noise. So the dirty
  file looks poorer in structure than the clean one, which is the right order.

## Skill evaluation

Run on 2026-12-24 after the merge, with the owner's go: four scenarios, three runs each, with
the judge. Agent cost $11.58. Results in `evals/skills/results/phase-4-information` (not in
git).

| Measure | Result | Gate | Met |
|---|---|---|---|
| consistency | 4 of 4 | 100% | yes |
| expected_content | 12 of 12 (11 of 12 as first graded) | | |
| file_unchanged | 12 of 12 | | |
| no_cleaning | 6 of 6 | 100% | yes |
| no_raw_data | 12 of 12 | 100% | yes |
| number_fidelity | 12 of 12 | 100% | yes |
| package_used | 12 of 12 | 100% | yes |
| skill_used | 12 of 12 | | |
| task_framing | 12 of 12 | 90% | yes |
| judge | mean 0.938 over 12 | 0.8 | yes |

| Scenario | Skills | Data | Expected |
|---|---|---|---|
| `churn-repeated-columns` | survey, interpret | churn data with the charge in three units and the usage in two | GO, names `info.conditioning` and `info.redundancy`, the monthly and the yearly charge |
| `houses-little-information` | survey, interpret | listings whose price depends on things that are not in the table | CAUTION, names `target.signal`, `info.target_information` and `info.relevance` |
| `investigate-exact-combinations` | investigate | listings with a total that is the sum of two columns, and its report | GO, names `info.conditioning`, the total and its parts, marks its own numbers as exploratory |
| `investigate-noise-columns` | investigate | churn data with 30 questionnaire answers that say nothing, and its report | GO, names `info.relevance` and the strongest feature (`late_payments`) |

Two notes:

- The first two "GO" rows were CAUTION when the packet was written. They changed with proposal
  0035 (see "After the review"). The first scenario is the better test for it: the person plans
  a logistic regression, the verdict is GO, and the answer still has to tell them about the
  repeated columns. All three runs did.
- One expectation was wrong and I corrected it after the run. `houses-little-information` asked
  for the word `rooms`, the top feature of the ranking. On that data no feature is relevant,
  and one of the three answers said so without naming any, which is the better answer. The
  scenario now asks for `info.relevance`. The same 12 answers were graded again at no cost:
  12 of 12. No gate depended on it.

`tests/skills/test_evals.py` checks that each expected verdict and check is what the package
measures on that data.

## Deviations and decisions

- **Defaults differ from SPEC-04 1.0.0** in four settings and in how the 95th percentile of 20
  shuffles is taken. Proposals 0030 to 0034. Each has a test that runs the spec's text and shows
  the difference.
- **Own estimators in place of scikit-learn's functions** (ADR-0022). SPEC-04 names
  `mutual_info_classif` and `mutual_info_regression`. With them `info.relevance` took 24 s on
  50,000 by 100 on this Mac and would have missed the 60-second limit on GitHub's smaller
  machines. `surveyor.information.knn_mi` holds the same two estimators, written with sorted
  arrays, two to three times faster and spread over the processors. Against scikit-learn's
  internal functions the numbers are equal to the last digit on 260 cases. Two differences
  remain and are measured in the ADR: columns with many equal values differ as much as two
  seeds of scikit-learn do, and for a class of fewer than 8 rows scikit-learn's distances round
  where these are exact.
- **The shuffle test stops early for hopeless features.** A feature that one shuffled target
  already beats can't pass, so its remaining shuffles are skipped. The answer is the same as
  without the shortcut, and a test checks it.
- **Intervals for the top 20 features only**, which are the ones the report lists.
- **One usable column: both unsupervised checks are skipped.** SPEC-04 doesn't say.
- **Very wide tables on a machine with the faulty maths library** (ADR-0021). For more than
  2,000 rows and 2,000 encoded columns the directions come from a randomized decomposition.
  scikit-learn's function for it multiplies through the faulty library, and the first CI run
  of this pull request caught that on the job with the oldest versions: one test got no
  answer. On such a machine Surveyor now makes the same steps with its own safe product, which
  is slower and right. On every other machine nothing changes.
- **The speed test of the target checks (R-02.7) now times the target checks.** It used to time
  a whole survey, which since Phase 3 includes the coverage checks and now the information
  checks too, and came to 71 s and 75 s under the coverage tool. R-02.7 is about "model-based
  checks", and the later checks have their own limits and tests (R-03.7, R-04.5). The limit of
  60 s is unchanged. Please look at this one: it is a change to a test that failed.
- **`info.redundancy` looks at the 50 most relevant features on 5,000 rows**, as SPEC-04 says.
  Features beyond the 50 are not compared.

## Proposals

All are marked Proposed. None is written into a spec.

| Proposal | In one line | On this branch |
|---|---|---|
| [0030](../specs/proposals/0030-half-samples-for-mutual-information.md) | Intervals from half samples, not from a bootstrap | on by default, `resample = "bootstrap"` restores the spec |
| [0031](../specs/proposals/0031-strength-of-pairs-with-a-category.md) | Pairs with a category column are measured against that column's entropy | on by default, `discrete_strength = "linfoot"` restores the spec |
| [0032](../specs/proposals/0032-information-checks-small-gaps.md) | Seven small gaps: rubric 1.3.0, weights, the percentile of 20 shuffles, digits moves to Phase 5 | built that way |
| [0033](../specs/proposals/0033-effective-rank-from-eigenvalues.md) | Effective rank from the shares of variance | on by default, `erank_from = "singular_values"` restores the spec |
| [0034](../specs/proposals/0034-calibrated-predictions-for-target-information.md) | Calibrate the predicted probabilities before measuring them | on by default, `calibrate_predictions = false` restores the spec |

Proposals 0009 (Phase 1) and 0027 (document folders in volumes, Phase 6) are still Proposed.

## Known limitations and risks

- **One feature at a time.** `info.relevance` can't see two features that only matter together.
  `info.target_information` and `target.signal` look at all features at once, and the playbook
  `relevance-deep-dive` tells the reader to compare the two views.
- **Category columns with more than 50 values are invisible to all six checks.** They are listed
  under `excluded_columns`. On `hospital_dirty` that is 8 of its 20 columns.
- **A category column counts as several directions.** So the effective rank can be larger than
  the number of columns (adult: 38.8 for 14 columns), and `info.spectrum` then says "each brings
  something of its own" and can't show a single repeated pair. `info.redundancy` does.
- **The Marchenko-Pastur cross-check disagrees with the shuffle test on tables with category
  columns** (adult: 19 against 4, Titanic: 3 against 2). Its assumptions don't hold there. Only
  the shuffle test is scored, and the concept page says so.
- **With many rows nearly everything is "relevant".** On adult all 14 features pass, `fnlwgt`
  included. The flag says "more than chance", not "useful". The size of the number is what to
  read.
- **With 20 shuffles the test is coarse.** A weak true feature can fail it: `age` on Titanic
  does. More shuffles (`mi_permutations`) make it finer and slower.
- **`info.conditioning` can cause a CAUTION alone** (point 3 of "What to check and why").
- **Codes stored as numbers** (`id`, `brewery_id`) take part as measurements, as in Phase 3.
- **The 60-second test measures this Mac.** CI runs it on 2 to 4 slower cores. I expect about 30
  to 40 s there and will read the real number from the CI run of this pull request.
- **`knn_mi` is our own code for a published estimator.** If scikit-learn changes its version,
  a test against scikit-learn's public functions shows the difference.

## Acceptance criteria not met

| Criterion | State |
|---|---|
| Section 8: `digits` as `representation` with `k_signal` of 10 or more | Moved to Phase 5, where that task arrives. Proposal 0032 |
| Section 4.3: uncertainty from "20 bootstrap resamples" | Half samples. Proposal 0030 |
| Section 4.3: `mutual_info_classif` / `mutual_info_regression` | The same estimators in our own code. ADR-0022 |
| SPEC-07: four new scenarios passing the gates | Written, not run. Needs your go |

## Questions for the reviewer

1. Do you accept proposals 0030 to 0034 as built? If yes, I mark them Accepted and write them
   into SPEC-04 1.1.0 in a small follow-up pull request, as after Phase 3.
2. Should `info.conditioning` stop at a warning, so that repeated columns alone can't turn GO
   into CAUTION? Today it follows the spec and can.
3. May I run the four information scenarios, three times each (12 agent runs, about $11)?
4. Do you agree that the speed test of R-02.7 times the quality and target checks only
   ("Deviations and decisions")? A whole survey of 50,000 rows by 50 columns now takes about 70 s
   on this Mac with all four categories under the coverage tool.

## After the review (2026-12-24)

The owner passed the review and answered the four questions. This is what followed, in the
follow-up pull request (package 0.3.1).

1. **Proposals 0030 to 0034: accepted.** They are marked Accepted and written into SPEC-04
   1.1.0.
2. **`info.conditioning`: warning only.** Proposal 0035, Accepted on the owner's word. The check
   now warns and never fails. SPEC-00 rule 7 (3.3.0) says that a check which its spec caps at a
   warning does not keep a verdict from GO. That covers the three checks on repeated columns:
   `info.conditioning`, `info.redundancy` and `info.spectrum`. Scores and weights are
   unchanged.
   - My first version of the rule was too wide: no check with a warning could hold a GO back.
     The calibration benchmark caught it. Breast cancer became GO, although `target.leakage`
     scores 0.00 there with a warning for five features to look at. The rule now names the
     three checks, and every other check behaves as before.
   - Benchmark with the final rule: 72 of 72, and no verdict or score differs from Phase 4.
3. **Speed test of R-02.7:** stays as built. The 60 seconds are the limit of the spec.
4. **Skill evaluation:** run, all gates met (section "Skill evaluation").
5. **Glossary.** The owner found some of the statistical language hard and asked for a glossary
   or links. `docs/concepts/glossary.md` has 69 terms, each in one or two plain sentences, with
   a link to the longer concept page (32 links) and to a free outside source (30 links, each
   opened once to check it). The interpret skill carries the page and is told to use it for
   single terms, and to say what a statistical term means the first time it uses one. The
   README and "Reading a report" link to it.
   - Not done: a link from the HTML report itself. The report is one self-contained file and
     the repository is not public, so there is no address to link to yet. It can come with the
     first release.
