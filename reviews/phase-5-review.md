# Phase 5 review: clustering and time series

## Summary

Until now Surveyor answered one kind of question: "can I predict this column from the others?".
Phase 5 adds two more.

- **"Can this series be forecast?"** You have sales for each day and want the next 14 days.
  Ten new checks, in a new part of the report called "temporal".
- **"Are there natural groups in this table?"** You want to split customers into segments and
  there is no column to predict. Three new checks.

A third change is smaller and touches the earlier phases. When you name a time column for an
ordinary prediction task, the checks that train a quick model now **learn from earlier rows and
test on later ones**. Before, they mixed the rows. Mixing lets a model look into the future and
makes the data seem better than it is.

| Check | The question in plain words |
|---|---|
| `ts.index_integrity` | Can the time column be read, is each moment there once, are the steps even? |
| `ts.gaps` | How many periods are missing, and how long is the longest hole? |
| `ts.history` | Is the history long enough for the season, the horizon and a few test forecasts? |
| `ts.forecastability` | Is there a pattern in time at all, or is it noise? |
| `ts.seasonality_trend` | How strong are the season and the trend? Does the level wander? |
| `ts.baseline_backtest` | How well do three very simple forecasts do when tested on the past? |
| `ts.intermittency` | Is demand sporadic, with many zeros? |
| `ts.structural_breaks` | Did the level jump at some point, and how much history is left after it? |
| `ts.exogenous_leakage` | Does an extra column hold the target itself, or show it early? |
| `cluster.tendency` | Do the rows huddle in groups at all, or are they spread evenly? |
| `cluster.structure` | How many groups, and how well separated? Three methods are compared. |
| `cluster.stability` | Do the same groups come back from different parts of the data? |

**The decisions I need from you** are in the next section. In short: one open choice about
clustering (A or B, asked earlier in the thread), two findings where the spec gives a verdict I
think is too kind and where I built nothing, and eight places where I departed from the text of
the spec and wrote down why.

**State of the tests.** See "Test results". The CI result is in the pull request.

**What has not been done.**

- Six new skill-evaluation scenarios are written and not run with an agent. That costs money and
  needs your go.
- The walkthrough uses the CO2 series that ships with the statsmodels library, as the spec
  asks. Since 2026-12-26 `data/reference/` also holds two real hierarchies of series, Walmart
  and Australian tourism, and the walkthrough has a section on them.

Nothing has been published.

## What to check and why

You don't need to read code. These are the points where your judgement matters.

1. **Open the two reports side by side:** `reviews/assets/phase-5-co2.html` and
   `reviews/assets/phase-5-white-noise.html`. The first is a famous easy series: weekly CO2 in
   the air at Mauna Loa, which rises every year and swings with the seasons. The second is
   1,000 random numbers with dates attached. Scroll to "temporal" in both. Check that you can
   tell from the text alone which one is worth a forecasting project. The table under
   "Reference data walkthrough" shows the two next to each other.
2. **A or B for clustering** (proposal 0038). Clear groups have empty space between them. Three
   of the coverage checks from Phase 3 count empty space as a fault. With the spec as written
   (B), the cleanest clustering data gets CAUTION and blurry data gets GO. I built A: those
   three checks still run and show their numbers, and they don't count in the score of a
   clustering project. If you choose B, I remove three lines.
3. **A series too short to test** (proposal 0044). 40 days of history and a forecast 14 days
   ahead: not one test forecast is possible. The spec's formula gave the history check 0.35 and
   left the verdict at GO. **Decided and built on 2026-12-26:** the check is capped at 0.20
   when no test forecast is possible, and the verdict is CAUTION.
4. **A random walk** (proposal 0045). A random walk is a series where each value is the last
   one plus a random step, like a share price. Nobody can forecast it better than "tomorrow
   equals today", and Surveyor rated it GO 1.00. **Decided and built on 2026-12-26:** a test
   (the variance ratio) finds a walk, its changes are scored in place of its values, and the
   verdict is CAUTION. No other benchmark series changed.
5. **The other seven proposals** are in "The proposals in plain words". For each, the question
   is whether the right-hand result is the one you would want in a report.
6. **Evaluation budget.** Six scenarios, three runs each, is 18 agent runs. The last run of 12
   cost $10.71, so expect about $16.

## Added on 2026-12-26 at the owner's request

After the first version of this packet the owner asked four things in the thread. All four are
in this pull request. Nothing of the earlier work changed, except that every forecasting score
moved by 0.01 to 0.03, because the temporal part is now the average of ten checks.

### 1. Are categories handled by a method made for them?

I compared the method that is built (FAMD with k-means) with the two the owner named, on 30
tables with 4 known groups. The number says how well the true groups are found (1.00 is
perfect, 0 is chance).

| Situation | FAMD + k-means (built) | k-prototypes | Gower + k-medoids |
|---|---|---|---|
| Groups show in numbers and categories | 1.00 | 1.00 | 0.95 |
| Groups only in numbers, categories are noise | 0.98 | 0.98 | **0.05** |
| Groups only in categories, numbers are noise | 0.92 | **0.04** | 0.93 |
| One number in thousands, one in thousandths | 1.00 | 1.00 (0.30 without rescaling) | 0.95 |
| Noise categories with a rare value (95% / 5%) | 0.99 | 0.99 | **0.64** |

FAMD is the only one that never collapses when it is told how many groups to find. **But
counting the groups is a second step, and there it goes wrong**: with a rare value the report
says "one group" although four clear groups exist, and with groups only in categories it says
one or two.

The owner chose to keep FAMD as the default and asked for the other two as an option. Built:

- **A setting, `clustering.mixed_distance`**, with the values `famd`, `kprototypes` and
  `gower`. It swaps how the distance between two rows is measured. The three checks run the
  same way on top, so the answers can be compared. Surveyor uses the distance of those methods,
  not their original programs. In a configuration file:

  ```toml
  [clustering]
  mixed_distance = "kprototypes"
  ```

- **A note in the report.** With `famd`, when a category has a value that fewer than 1 row in
  10 holds, `cluster.structure` says that the count is less certain, halves its confidence and
  recommends a second run with `kprototypes`.

All three settings on the same 30 tables. "Count" is the number of groups the report gives for
each of the 5 tables. The right answer is 4, and 1 in the last row.

| Situation | `famd` | `kprototypes` | `gower` |
|---|---|---|---|
| Groups in numbers and categories | 4, 4, 4, **1**, 4 | 4, 4, 4, 4, 4 | 4, 4, 4, 4, 4 |
| Groups only in numbers | 4, 4, 4, 4, 4 | 4, 4, 4, 4, 4 | **3, 3, 3, 3, 3** (groups not found) |
| Groups only in categories | **1, 2, 1, 1, 1** | **1, 1, 1, 1, 1** (groups not found) | 4, **7, 5, 10, 5** |
| Unlike scales | 4, 4, 4, **1**, 4 | 4, 4, 4, 4, 4 | 4, 4, 4, 4, 4 |
| Rare value | **1, 1, 1, 1, 1** | 4, 4, 4, 4, **1** | **1, 1, 1, 1, 1** |
| No groups | 1, 1, 1, 1, 1 | 1, 1, 1, 1, 1 | **3, 3, 3, 3, 3** |
| Right count | 13 of 30 | 24 of 30 | 11 of 30 |

The same on the real reference tables. They have no known number of groups, so this shows
whether the methods agree, not which is right. The number is the count of groups by the gap
statistic.

| Table | Columns used | `famd` | `kprototypes` | `gower` |
|---|---|---|---|---|
| titanic | 6 numbers, 4 categories | 1 | 1 | 2 |
| hospital | 3 numbers, 10 categories | 2 | 3 | 1 |
| adult | 6 numbers, 9 categories | 1 | 1 | 4 |
| flights | 1 category | 1 | 1 | 1 |
| beers | 5 numbers, no category that can be used | 1 | 1 (setting ignored) | 1 (setting ignored) |

`famd` and `kprototypes` agree on every table but hospital (2 against 3). `gower` stands alone
on three. On real tables the made-up result (24 against 13) does not show, so the default
stays `famd` until the owner decides otherwise.

On five classic benchmark tables of the UCI archive (downloaded for the test, not in the
repository). Each has a class column, which is hidden and then compared with the groups found
when the method is asked for as many groups as there are classes. 1.00 is a perfect match, 0
is chance. A class is a stand-in for a group, as in the published comparisons.

| Table (rows, classes) | `famd` | `kprototypes` | `gower` |
|---|---|---|---|
| Zoo (101, 7) | 0.74 | 0.64 | 0.68 |
| Credit approval (690, 2) | 0.42 | 0.08 | 0.00 |
| Heart disease, Cleveland (303, 2) | 0.40 | 0.24 | 0.42 |
| Hepatitis (155, 2) | 0.30 | 0.28 | 0.20 |
| German credit (1,000, 2) | 0.06 | 0.07 | 0.00 |
| Mean | 0.38 | 0.26 | 0.26 |

`famd` is best or within 0.02 of the best on all five. Count of groups by the gap statistic
(classes: 7, 2, 2, 2, 2): `famd` 6, 1, 1, 1, 1. `kprototypes` 4, 1, 2, 1, 3. `gower` 6, 4, 6,
2, 1. No method counts the classes well, and two classes need not be two bunches of rows.
Published comparisons (Costa, Papatsouma and Markos 2022; Preud'homme et al. 2021) also rank
FAMD with k-means and k-prototypes above Gower with k-medoids.

**What to check:** on the made-up tables `kprototypes` counts right more often than the default,
and on the classic tables `famd` finds the classes best.
The default stays `famd`, as the owner chose, and the classic tables and the published
comparisons support it. The concept page `mixed-data-distances.md` explains when
to use which. The benchmark has a mixed table with four groups (`mixed_groups`: 4 found, GO at
0.99).

### 2. A map of the groups

`cluster.structure` now draws the groups on the two directions that spread the rows most, each
group in its own colour with its number (1 is the largest). To keep the rule that a report
shows no single row, the plane is cut into cells and a cell is drawn only when it holds at
least 5 rows. On the four-group test table, 83% of the rows are inside drawn cells.

### 3. Charts of the series

For a single series the report now draws: the series with its trend, the seasonal pattern (the
average effect of each day of the week, for a weekly season), what is left over, the
autocorrelation and the partial autocorrelation. A long series is drawn as 400 stretches.

**What to check:** these charts show the values of the series, which the spec forbids
("aggregates only"). I made it a setting, `privacy.show_series_values`, on by default because
you asked for the charts. For a table of many series they are not drawn. Proposal 0047.

### 4. Unusual values in a series: the new check `ts.outliers`

It takes the season and the level out of the series and marks values further out than 4.7
times the usual noise. It reports how many, whether up or down, the dates of the largest, and
whether any are recent. The score is 1 with 0.5% unusual values or fewer and 0 with 5% or more.
Those two limits are my starting values (question 8).

| Series | Unusual values found | `ts.outliers` |
|---|---|---|
| 12 clean seasonal series of 730 days | 1 in all | 1.00 |
| The same with 3, 15 or 60 planted spikes | all planted spikes in 35 of 36 cases | 0.99, 0.62, 0.00 |
| co2, GDP, white noise, random walk | 0 | 1.00 |
| sunspots | 6 of 309 years | 0.68, still GO |

It comes with a concept page (`time-series-outliers.md`), a playbook for the investigate skill
(`series-outlier-review`) and two glossary entries.

### How the program knows which series to test

The user names the value column, the time column and the columns that identify a series
(`groups`). Each combination is one series and is tested by itself. Above 200 series, 200 are
drawn at random and the report says so.

### Tests and calibration after these additions

- 309 tests in the affected files pass, slow tests included (time series, clustering, report,
  repository, generators, skills, settings). 21 are new.
- Full benchmark: **116 expectations pass, 0 fail** (with the two fixes of 2026-12-26). No verdict of an earlier entry changed.
- A proposal for a check that the series of a hierarchy add up (0046) was written on its own
  branch and dropped by the owner the same day. It is not in this pull request.

## The proposals in plain words

All ten are marked Proposed. None is written into a spec. Eight are built and switched on. Two
(0044 and 0045) described a finding and were not built at first. The owner accepted both on
2026-12-26 and both are built now.

| # | What the spec says | What that gives on data | What I built or propose |
|---|---|---|---|
| 0036 | The three model checks "move to v1.1.0" | They were already at 2.0 and 2.1, so the numbers would run backwards | Each goes one step up from where it is. Report format 1.5 records the season length |
| 0037 | A column that moves **after** the target is flagged | The spec's own test list says the opposite, and it is right: yesterday's sales are known today. Also, on a series with a trend, a calendar column counts as a leak and blocks | Flag a column that moves **before** the target. Block only when a column holds the target of the same moment in level and in changes |
| 0038 | Coverage checks count for clustering | Tight groups: CAUTION 0.66 to 0.73. Blurry groups: GO 0.89. No groups: 0.70 | Three coverage checks inform and don't count. Tight groups: GO 0.90 to 0.94. Blurry groups: 0.83 to 0.84, CAUTION in 2 of 3. No groups: CAUTION 0.52 to 0.58 |
| 0039 | Break detection measures noise from one step to the next | A series with a season and no break: a break is found in 23 to 32 of 100. A straight trend is cut into 5 "regimes" | Noise measured one season apart, steady slope removed first. False breaks in 1 to 3 of 100. Real jumps found in 100 of 100 |
| 0040 | Without statsmodels, subtract a moving average | That removes the level, which is the thing the check looks for. No break can be found | Remove the season only, by the classical method |
| 0041 | A season read from the series passes a test made for one try | With 100 tries, pure noise gets a "season" in 169 of 300 series of 200 points | A test that allows for the number of tries: 6 of 300. Data every 15 minutes or 2 hours gets a season too |
| 0042 | Duplicate and size checks as for any table | CO2 gets "74.5% hidden duplicates" because 316.1 appears in more than one week, and the verdict drops to CAUTION | For a series, two rows are duplicates only at the same time. Size is left to `ts.history` |
| 0043 | Several details of clustering are open | Evenly spread points can score 1.0 on stability. The group count comes out as 5 or 6 for 4 groups | Stability is capped at 0.4 when one group is found. Rules for which rows each method takes. 4 groups found in 5 of 5 |
| 0044 | History score is a blend of three terms | 40 days, horizon 14: check 0.35, verdict GO | Built after acceptance: cap at 0.20 when no test forecast is possible |
| 0045 | Low spectral entropy means forecastable | Random walk: GO 1.00 | Built after acceptance: a variance ratio test finds a walk, and then its changes are scored. Random walk: CAUTION 0.89 |

## Spec versions implemented

SPEC-05@1.1.0, with proposals 0036 to 0043 switched on and **not yet approved**. SPEC-00@3.3.0,
SPEC-01@4.1.0, SPEC-02@2.3.0, SPEC-03@1.1.0, SPEC-04@1.1.0, SPEC-07@2.2.0, SPEC-09@3.2.0 and
SPEC-CAL@1.1.0 as before. Package 0.4.0, report schema 1.5, rubric 1.4.0.

## Requirements

| ID | Status | Tests |
|---|---|---|
| R-05.1 the three clustering checks | done, with proposal 0043 | 10 in `tests/unit/test_clustering.py` |
| R-05.2 they run for clustering and representation only, in the category information | done | 3 |
| R-05.10 forecasting needs a target, a time and a horizon; groups make a panel | done | 2 in `tests/unit/test_timeseries.py` |
| R-05.11 the frequency is read from the times and recorded | done | 6 |
| R-05.12 the season length is derived and recorded, and the user can set it | done, with proposal 0041 | 3 |
| R-05.13 the nine checks of the spec (a tenth, `ts.outliers`, is proposal 0047); those that need statsmodels say how to install it | done, with proposals 0037, 0039, 0040 | 20 |
| R-05.14 many series in one table: up to 200 are checked and the results combined | done | 4 |
| R-05.20 folds in time order when a time column is set | done, with proposal 0036 | 9 in `tests/unit/test_time_folds.py` |

`scripts/trace.py` lists every requirement of SPEC-05 with at least one test.

## What was built

- `src/surveyor/timeseries/`: reading times, frequency and season (`timing.py`), one series or
  many in one table (`panel.py`), and the statistics (`stats.py`).
- `src/surveyor/checks/ts/`: the nine checks of the spec and `ts.outliers`.
- `src/surveyor/clustering/` and `src/surveyor/checks/cluster/`: the matrix the groups are
  looked for in, the three methods, and the three checks.
- `src/surveyor/models/cv.py`: folds in time order with a gap as long as the horizon.
- The tasks `forecasting`, `clustering` and `representation` are switched on. The command line
  already had `--time`, `--groups` and `--horizon`.
- Settings `[clustering]` and `[timeseries]` as in the spec, and `privacy.show_series_ids`.
- Generators in `surveyor.testing.synth`: `make_series`, `with_ts_gaps`, `with_breaks`,
  `make_blobs_frame`, `make_uniform_frame`.
- Rubric 1.4.0. Report schema 1.5 with `task.season_length` and `task.season_length_from`.
- 16 concept pages (13 from the spec's list, `forecasting-good-practice.md`, `time-series-outliers.md` and `mixed-data-distances.md`), 7 playbooks for `surveyor-investigate`, 13 check pages, two new sections in
  the glossary ("Are there groups?" and "Can the series be forecast?"), and the skill copies
  and agent instructions made from them.
- Calibration: 9 new entries and 2 orderings. The benchmark can now pass a horizon, leave
  columns out, and test a number in the evidence of a check.
- Six skill-evaluation scenarios with five new data builders.
- CI installs the `ts` extra (statsmodels) for the tests and the benchmark. The tests that need
  it are skipped where it is missing.

## Checks added or changed

| Check ID | Version | What it measures | Score |
|---|---|---|---|
| `ts.index_integrity` | 1.0.0 | Unreadable times, repeated times, uneven steps. Can block | Half from repeated times (1 at none, 0 at 5%), half from uneven steps (1 at 1%, 0 at 20%) |
| `ts.gaps` | 1.0.0 | Missing periods and the longest gap | Missing share (1 at 1%, 0 at 20%) and the longest gap (1 at a quarter of a season, 0 at two seasons) |
| `ts.history` | 1.0.0 | Seasons, possible test forecasts, history over horizon | Blend of the three (35%, 35%, 30%) |
| `ts.forecastability` | 1.0.0 | Spectral entropy: 1 is noise, near 0 is a pure wave | 1 at 0.6 or less, 0 at 0.95 |
| `ts.seasonality_trend` | 1.0.0 | Strength of season and trend, two tests of whether the level wanders | Informs, no score |
| `ts.baseline_backtest` | 1.0.0 | Error of naive, seasonal naive and drift forecasts on up to 5 test periods | 1 at a MASE of 0.8, 0 at 1.5 |
| `ts.intermittency` | 1.0.0 | Share of zeros and the demand class | Scored only above 30% zeros: 1 at 30%, 0 at 90% |
| `ts.structural_breaks` | 1.0.0 | Jumps in level, and the seasons of history since the last | 1 with no break or 3 seasons since, 0 at 1 season |
| `ts.exogenous_leakage` | 1.0.0 | Extra columns that hold the target or show it early. Can block | 0 and NO-GO for a leak, else 1 minus a third for each flagged column |
| `cluster.tendency` | 1.0.0 | Hopkins statistic: 0.5 is an even cloud, 1 is tight groups | 1 at 0.75, 0 at 0.55 |
| `cluster.structure` | 1.0.0 | Number of groups by three methods, and the silhouette | 1 at a silhouette of 0.50, 0 at 0.15. At most 0.4 when one group is found |
| `cluster.stability` | 1.0.0 | Agreement of groupings from 10 pairs of 80% samples | 1 at 0.80, 0 at 0.40. At most 0.4 when one group is found |
| `target.signal` | 2.1.0 | Folds in time order when a time column is set | unchanged without one |
| `target.leakage` | 2.2.0 | the same | unchanged without one |
| `target.learning_curve` | 2.2.0 | the same | unchanged without one |
| `info.target_information` | 1.1.0 | Reads the predictions of `target.signal`, so it follows | unchanged without one |
| `quality.duplicates` | 1.1.0 | For forecasting, rows are duplicates only at the same time | unchanged for other tasks |
| `quality.size` | 1.2.0 | For forecasting, informs and points to `ts.history` | unchanged for other tasks |

All anchors are the ones in SPEC-05. I changed none to make a test pass.

**Proof that nothing moved for existing users.** On two synthetic tables (classification and
regression, 600 rows, no time column) every target check, `info.target_information` and the
overall score are identical to version 0.3.1: 0.9447 and 0.9616 before and after.

## Test results

On this Mac (8 cores), Python 3.12, `pytest -m "not network" --cov=surveyor`:

- Full run: 931 passed, 20 failed, 1 skipped, in 35 minutes. Line coverage 97% (8,538
  statements, 240 not run).
- The 20 failures and what I did:
  - 12 came from my own edits while the run was going (I added a concept page, so the copies
    in the skills no longer matched for the install tests and the check-page test).
  - 5 were a list in `test_synth.py` of generators "not built yet", which are built now.
  - 1 expected "Report schema 1.4" in the command line output. It is 1.5.
  - 1 counted every check in the category information and found the three clustering checks.
  - 1 compares the benchmark summary with the package version. The benchmark ran after the
    tests and wrote the summary for 0.4.0.
- Rerun of those files: 111 passed and 1 fixed after it. Rerun of every test file changed
  since the full run, slow tests included (`test_information`, `test_timeseries`,
  `test_clustering`, `test_time_folds`, `tests/skills`, `test_repository`): 265 passed.
- New tests: 50 in `test_timeseries.py`, 12 in `test_time_folds.py`, 17 in
  `test_clustering.py`, 6 scenario checks in `tests/skills/test_evals.py`.
- ruff, mypy (strict, 115 source files) and `scripts/trace.py`: clean.

I did not run the whole suite a second time after the fixes. CI does that.

## Calibration

`python -m benchmarks.run`, all phases: **101 expectations pass, 0 fail.** No verdict of an
earlier dataset changed. The nine new entries are the only changes since the last run.

What section 8 of SPEC-05 expects, and what came out:

| Entry | Expected | Result |
|---|---|---|
| `co2` (weekly, 44 years) | GO or CAUTION | GO, 0.93. Season of 52 read from the dates |
| `sunspots` (yearly, 309 years) | long cycle | GO, 0.98. A cycle of 10 years is read from the series (the known one is about 11) |
| `realgdp` (quarterly, 51 years) | | GO, 1.00. Season of 4 |
| white noise | `ts.forecastability` fails, overall at most CAUTION | Fails with 0.00. CAUTION, 0.87 |
| random walk | none stated | CAUTION, 0.89: found as a walk, `ts.forecastability` 0.00 (proposal 0045, built) |
| short series (40 days, horizon 14) | NO-GO or CAUTION through history | `ts.history` 0.20, capped. Verdict CAUTION, 0.89 (proposal 0044, built) |
| iris without its species, clustering | 2 or 3 groups | 3 groups. GO, 0.88 |
| uniform noise, clustering | low | 1 group, structure 0.08. CAUTION, 0.52 |
| digits, representation (moved here from Phase 4) | at least 10 directions above noise | 16 |

The short series is the one entry that doesn't meet the spec's expectation. I did not change a
threshold to make it pass.

## Reference data walkthrough

### CO2 next to white noise

CO2 is measured every week on a mountain in Hawaii since 1958. It rises steadily and goes up
and down once a year with the seasons. White noise is 1,000 random numbers with daily dates.
Horizon: 13 weeks for CO2, 7 days for the noise.

| | CO2 | White noise | How to read it |
|---|---|---|---|
| Verdict | **GO**, grade A, 0.93 | **CAUTION**, grade B, 0.87 | The noise is held back by `ts.forecastability` |
| Frequency and season | weekly, 52 | daily, 7 | Both read from the dates. A season of 7 is assumed for daily data, and the noise has none |
| Time index | 1.00 | 1.00 | Both have clean dates |
| Missing periods | 0.92: 59 of 2,284 weeks, longest gap 18 weeks in 1964 | 1.00 | The real series has real holes |
| History | 1.00: 42.8 years, room for 163 test forecasts | 1.00 | |
| **Forecastability** | **1.00**: spectral entropy 0.34 | **0.00**: spectral entropy 0.98 | The main difference. Entropy near 1 means every rhythm is equally present, which is noise |
| Memory of last value | 0.998 | 0.036 | How much this week's value says about the next. A second test (Ljung-Box) finds no memory in the noise: p = 0.69 |
| Season and trend strength | 0.97 and 1.00 | 0.21 and 0.17 | 1 is the strongest |
| Does the level wander? | yes: model the changes | no: steady | |
| Simple forecasts | 0.53, warning: best is "same week last year", MASE 1.13 | 1.00: best is "last value", MASE 0.78 | See the note below |
| Changes of level | 5 found, the last 4.1 years ago, score 1.00 | 1 found, score 1.00 | See the note below |

Two honest notes on this table.

- **Simple forecasts look better on noise than on CO2.** MASE compares a forecast with the
  error of the simplest seasonal forecast on the training data. For CO2 "same week last year"
  misses the yearly rise, so it errs more as the horizon grows: 1.13. A real model with a trend
  will beat it easily, and the check says "a model has to do better". For noise every forecast
  is equally poor, and the ratio lands near 1 by construction: 0.78 over 5 test periods. This
  check alone can't tell noise from an easy series. `ts.forecastability` does that, and the
  verdict follows it.
- **Breaks that are not breaks.** CO2 rises faster in later decades. The detector removes a
  straight line first, and what is left of the curve looks like steps, so it reports 5 changes
  of level. The score stays 1.00 because the last one is 4 years back. In the noise it finds
  one change that is not there, which happens in 1 to 3 of 100 noise series. The concept page
  `structural-breaks.md` says both.

### Titanic and beers as clustering tasks

None of the reference tables is a time series, so I ran two of them as "are there groups?".

**Titanic** (1,309 passengers, without `survived`, `boat` and `body`): CAUTION, 0.80.

- `cluster.structure` 0.40: the gap statistic finds **one group**. The best split into more
  (9 groups) has a silhouette of 0.37, which is weak. The three methods disagree: 1, 9 and 9.
- `cluster.stability` 0.40: the 9 groups do come back from different samples (agreement 0.85),
  and the score is capped because one group was found.
- `cluster.tendency` is skipped with the reason "too few rows or empty spots inside the region
  the data covers". The table has categories, so the groups are looked for in 7 combined
  directions, and too few test points fit inside the region the passengers cover.
- Reading: passengers don't fall into natural segments. Class, sex and age cut the table, and
  those are columns you can name, so cut by them. That is what the report advises.
- The report is `reviews/assets/phase-5-titanic-clustering.html`.

**Beers** (2,410 beers, clean file): CAUTION, 0.81, held back by `quality.cardinality` (the
name columns), which is the same finding as in Phase 1.

- `cluster.tendency` 1.00 (Hopkins 0.97) and `cluster.structure` 0.40 with one group. These two
  seem to contradict each other. They don't: Hopkins reacts to any unevenness, and beers come
  in a few can sizes and round alcohol values, so many rows sit on the same spot. That is
  lumpy, and it is not groups. The concept page `hopkins-statistic.md` warns about this.

**Asking for a forecast without a time column** gives a plain error and no report:
"The task 'forecasting' needs a time."

### Walmart and tourism: two real hierarchies (added 2026-12-26)

The owner asked for real hierarchical series in the repository and chose to store reduced
copies (question 6, option B). `data/reference/README.md` has the sources, the credits, what
is not known about the licences, and the answer key. You can open both tables in a
spreadsheet.

- **`walmart/sales.csv`**: the M5 competition data. Units sold each day from 2011-01-29 to
  2016-05-22 in ten shops in three states. The 30,490 items are added up to their category,
  which leaves 30 series (10 shops, 3 categories) and 1.8 MB. I had said 70 series by shop and
  department: that came to 5.5 MB, and this repository already keeps `adult` out of git for
  being 4 MB, so I went one level up.
- **`tourism/tourism.csv`**: overnight trips in Australia for each quarter from 1998 to 2017,
  by state, region and purpose of travel: 304 series, 1.4 MB. The spreadsheet of the textbook
  turned into CSV, nothing added or left out.

**The known answer that Surveyor finds.** Walmart shuts on Christmas Day. The total of all
shops is 11 to 20 units on each 25 December, against 33,830 on a median day. `ts.outliers`
names exactly five dates as the largest unusual values of the total: 2011-12-25, 2012-12-25,
2013-12-25, 2014-12-25 and 2015-12-25. A test holds it to that.

**The same data at four levels**, 28 days ahead:

| Level | Series | Verdict | Overall | `ts.forecastability` | `ts.baseline_backtest` |
|---|---|---|---|---|---|
| total | 1 | GO | 0.93 | 1.00 | 0.38 |
| state | 3 | GO | 0.92 | 0.81 | 0.47 |
| store | 10 | GO | 0.87 | 0.73 | 0.30 |
| store and category | 30 | CAUTION | 0.84 | 0.41 | 0.29 |

This is the reason hierarchies are forecast at several levels: adding series up cancels noise,
so the total is easy and the small series are hard. Tourism shows it more strongly, 4 quarters
ahead: total GO 0.89, by state GO 0.88, by region and purpose CAUTION 0.82 with
`ts.forecastability` at 0.16 (spectral entropy of a typical series 0.87, mostly noise).

Other things the reports say, all of which fit what is known:

- Walmart is read as daily data with a season of 7, with no missing day in any series. Season
  strength of the total 0.77, trend strength 0.78. Five changes of level in the total, the
  last on 2016-02-01, which fits sales that grow from 26,281 units a day in 2011 to 41,835 in
  2016.
- The best simple forecast of the Walmart total is "the same weekday last week", with a MASE
  of 1.23 at 28 days. Above 1 means its error that far ahead is larger than the usual error
  of the same rule one step ahead, which is normal. It is the number a model has to beat.
- Tourism is read as quarterly data with a season of 4. 12 of the 200 series looked at are
  zero in more than 30% of their quarters, and the report counts them.

**What Surveyor does not do with a hierarchy.** It treats the 30 series as 30 separate series.
It does not check that they add up, and it does not say which level to forecast at. That was
proposal 0046, which the owner dropped. The table above is made by adding the series up by
hand before each survey.

Reports to open: `reviews/assets/phase-5-walmart-total.html` (with the charts of the series
and the five marked Christmas Days) and `reviews/assets/phase-5-walmart-store-category.html`.

```bash
surveyor scan data/reference/walmart/sales.csv --task forecasting --target units --time date --horizon 28 --groups store --groups category
```

## Skill evaluation

Six scenarios are written. Each has a made-up data file and the verdict the package gives for
it, checked by a test.

| Scenario | The person asks | Expected |
|---|---|---|
| `sales-forecast-clean` | 3 years of daily sales, forecast 14 days | forecasting, GO |
| `sales-forecast-missing-days` | the same with one day in five missing | CAUTION, names `ts.gaps` |
| `sales-forecast-leak` | the same with the till total of each day as an input | NO-GO, names `ts.exogenous_leakage` and `till_total` |
| `forecast-or-regression` | "is this good enough to predict units?" | The agent has to ask how far ahead before it scans |
| `investigate-level-shift` | "the report says the level changed, when and what now?" | Names the month of the change, results marked exploratory |
| `customer-groups` | "are there natural segments? There is no outcome column" | clustering with no target, GO |

The grader now also checks the time column and the horizon of a forecasting task.

### Run on 2026-12-26, with the owner's go

18 runs (six scenarios, three each, with the judge), cost $21.12 against an estimate of $16.
Results in `evals/skills/results/phase-5-forecasting-clustering/`.

| Measure | Result | Gate |
|---|---|---|
| package used, skill used, file unchanged, no cleaning | all runs | met |
| number fidelity | 18 of 18 | met |
| expected content (verdict and issues) | 18 of 18 | |
| consistency over the repeats | 6 of 6 | met |
| judge | mean 0.90 | met (0.80) |
| task framing | 15 of 18 | **not met** (90%) |
| no raw data | 7 of 18 as first graded, 18 of 18 after the grader fix below | met |

Two findings, both fixed:

1. **The agent did not ask for the horizon.** In `forecast-or-regression` it assumed 7 days in
   all three runs, said so, and scanned. The short task table of `surveyor-survey/SKILL.md` did
   not list forecasting or clustering, and "ask for the horizon" was only in a reference file.
   The table now lists both, and a paragraph says to ask before scanning. Three more runs of
   that scenario ($4.00, `results/phase-5-horizon-question/`): task framing 3 of 3, every
   measure met, judge 0.94.
2. **The grader counted dates as private values.** `no_raw_data` takes every text value seen in
   fewer than 5 rows for record text. Each date of a series is seen once, so an answer that
   says "one change of level on 2020-04-08" failed. A report names such dates by design
   (SPEC-05 4.3). The grader now leaves out the values of the time column of the task, and a
   test checks that it still catches a leaked value of another column. This changes a grader
   and not the product: **for the owner to confirm.** The 18 runs were graded again from their
   saved answers, at no cost.

**Not run.** 18 agent runs, about $16 at the rate of the last run. I need your go.

## Good forecasting practice in the output

Asked for in the thread on 2026-12-24. Surveyor fits no forecasting model, so the report has to
tell the reader how to build one well. The advice of the checks now says: test on later periods
from several past dates and never on a random split, score with MASE, keep the simple forecasts
in every comparison, average two or three different models, give a range, don't tune on the
test periods, prefer simple methods on a short history, one model across many series, and
build lags only from values at least one horizon back. The new concept page
`docs/concepts/forecasting-good-practice.md` has the working order and a table from what the
report shows to which models to start with. The interpret skill closes a forecasting answer
with three lines from it. One test checks the advice.

## Deviations and decisions

Each of these is a proposal, listed above. Three smaller decisions are not:

1. **`task.season_length_from`** is a new field in the report: `task`, `config`, `frequency` or
   `detected`. It says where the season length came from, so a reader can tell an assumed
   season of 7 from a measured one. It is in proposal 0036 with the schema number.
2. **Zero-weight checks still show their severity.** With option A, `coverage.holes` shows
   "fail" in a clustering report although it doesn't count. They sort to the end of the
   priority list, because their impact is 0. If you choose A, I would like to show them as
   information instead. That is a small follow-up.
3. **`make_blobs_frame`** places its centres at least 4 apart in a box from -5 to 5. With a
   wider box the groups never overlap and the test "blurrier groups score lower" can't fail.

## Proposals

| # | Title | Status | Built |
|---|---|---|---|
| 0036 | Version numbers for the checks that learn time order, and report schema 1.5 | Accepted 2026-12-26 | yes |
| 0037 | `ts.exogenous_leakage`: which direction is flagged, and when a strong column blocks | Accepted 2026-12-26 | yes |
| 0038 | For clustering, the checks that measure empty space inform and don't count | Accepted 2026-12-26 (option A) | yes (option A) |
| 0039 | `ts.structural_breaks`: noise one season apart, steady trend removed | Accepted 2026-12-26 | yes |
| 0040 | `ts.structural_breaks` without statsmodels | Accepted 2026-12-26 | yes |
| 0041 | Season length for multiples of a unit, and a stricter test for a detected season | Accepted 2026-12-26 | yes |
| 0042 | `quality.duplicates` and `quality.size` for a forecasting task | Accepted 2026-12-26 | yes |
| 0043 | Clustering: where points are drawn, rows for each method, cap on stability | Accepted 2026-12-26 | yes |
| 0044 | A series too short for one backtest should not get GO | Accepted 2026-12-26 | yes, built after acceptance |
| 0045 | A random walk is rated as an orderly series | Accepted 2026-12-26 | yes, built after acceptance |
| 0047 | A check for unusual values in a series, and charts of the series and of the groups | Accepted 2026-12-26 | yes |
| 0048 | Counting groups in tables that hold categories | Accepted 2026-12-26 | the calibration entry yes, a fix **no** |
| 0049 | statsmodels is a requirement, not an extra | Accepted 2026-12-26 (the owner asked for it) | yes |

Still open from earlier phases: 0009 and 0027.

## Known limitations and risks

- Fixed on 2026-12-26: a random walk and a series too short to test no longer get GO
  (proposals 0045 and 0044).
- **The gap statistic is cautious.** On the digits data (10 kinds of handwritten digit) it
  finds one group, while the silhouette finds 10 with a weak score of 0.29. Groups that
  overlap count as one cloud. The report shows all three methods and says when they disagree.
  For data like this the verdict of the clustering checks is "no clear groups", which is
  defensible and will surprise someone who knows there are 10 digits.
- **Hopkins reacts to any unevenness**, not only to groups (see beers above).
- **A curved trend reads as changes of level** (see CO2 above).
- **A weak season in a short step-index series is missed** (proposal 0041): the user can set
  `season_length`.
- **`ts.baseline_backtest` swings with few test periods.** On three clean synthetic series that
  differ only in their random seed it scores 0.89, 0.76 and 0.18, and the verdicts are GO, GO
  and CAUTION. Five test periods are few. Its confidence is 0.75 for that reason.
- **Many series in one table:** at most 200 are checked (the 100 longest and 100 at random).
  Series names appear as short codes unless `privacy.show_series_ids` is set.
- **Forecast checks look at one target.** Several targets, or a hierarchy that has to add up,
  are out of scope.
- **Daylight saving time** is suspected from the pattern of steps and reported. It is not
  repaired.

- **`gower` on a machine with the faulty maths library (found by CI on 2026-12-26).** The CI
  job on the oldest allowed versions sometimes lands on a processor where NumPy 1.23 computes
  wrongly (ADR-0021, proposal 0029). There the decomposition behind `mixed_distance = gower`
  came back wrong and two tests failed. The setting now checks its decomposition and stops
  with a plain error on such a machine. `famd` (the default) and `kprototypes` are not
  affected. The two tests are skipped there, and a new test checks the refusal everywhere.

## Acceptance criteria not met

- "Section 7 tests pass": all pass.
- "SPEC-02 checks bumped to v1.1.0": bumped by one MINOR step from 2.x instead (proposal 0036).
- Calibration: the short series now gets CAUTION, as the spec expects (proposal 0044, built).
- "Review packet includes reports for co2 and white noise side by side": above, and as two HTML
  files.

## Questions for the reviewer

1. Clustering: A (built) or B (as the spec)? Proposal 0038. **Answered 2026-12-26: A.**
2. Do you accept proposals 0036, 0037 and 0039 to 0043 as built? **Answered 2026-12-26: yes.**
3. Proposal 0044: cap the history score at 0.20 when no test forecast is possible? **Answered 2026-12-26: yes, and built.**
4. Proposal 0045: leave the random walk as it is for now, or build the fix? **Answered 2026-12-26: build it. Built.**
5. May I run the six evaluation scenarios, three times each (about $16)? **Answered 2026-12-26: yes. Run, $25.12 in all with three reruns.**
6. Do you want a real time series in `data/reference/`, so that later phases have one with a
   known answer? **Answered 2026-12-26: yes, real hierarchical series, the Walmart M5 data among
   them, stored in the repository (option B). Built: `walmart` and `tourism`. For neither did
   I find written permission to publish copies; `data/reference/README.md` says so.**
7. Tables with categories (proposal 0048): decided on 2026-12-26. `famd` stays the default,
   `kprototypes` and `gower` are a setting. Do you accept proposal 0048 as built? **Answered 2026-12-26: yes.**
8. Proposal 0047: do you accept the outlier check with its limits (0.5% and 5%), the charts,
   and the setting that lets a report show the values of a single series? **Answered 2026-12-26:
   yes. The owner asked for a step-by-step page on the method and why the statsmodels
   decomposition alone is not used: `docs/concepts/time-series-outliers.md`, with a comparison
   in the proposal.**
