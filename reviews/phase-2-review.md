# Phase 2 review: Tasks and scoring

## Summary

You can now tell Surveyor what you want to predict. Eight new checks then look at that column: is there
a pattern to learn, does another column give the answer away, are the classes balanced, and would more
rows help? All 524 tests pass, coverage is 99%, every SPEC-02 requirement has a test, and all 57
calibration tests pass. Nothing has been published.

The main weakness: the check that should stop you when a column is a copy of the answer misses copies of
numbers with a long tail, such as prices. That is the spec's rule, and proposal 0014 would fix it.

## What to check and why

You don't need to read the code. These five steps take about 15 minutes and cover what the tests
can't judge.

1. **Scan Titanic and decide whether you agree with the report.**

   ```bash
   surveyor scan data/reference/titanic/titanic.csv --task classification --target survived
   ```

   Open `surveyor-report.html` and read it next to [the walkthrough](#titanic-against-what-we-know)
   below. *Why:* we know how this story ended, so you can tell whether Surveyor points at the right
   things.
2. **Scan a file of your own** with a column you'd like to predict. Use `--task regression` if it's a
   number. *Why:* you know your data, and I only tested on public files.
3. **Read one concept page,** for example [leakage](../docs/concepts/leakage.md). Would a colleague who
   isn't a statistician follow it? *Why:* plain language is a goal of the project, and no test measures
   it.
4. **Look at the verdicts under [Calibration](#calibration).** Would you have made the same call? Look at
   `breast_cancer`, which gets CAUTION, and `adult+minority_1pct`, which gets GO. *Why:* what GO should
   mean is your decision.
5. **Answer the questions at the end.** *Why:* four proposals and the first release wait for you.

On the pull request page, also check that the CI checks are green.

## Spec versions implemented

SPEC-02@1.1.0, SPEC-00@3.0.0, SPEC-01@2.0.0 and the Phase 2 entries of SPEC-CAL@1.0.0. The specs now
hold the proposals you accepted: 0007, 0008 (laptop upload, built in S1), 0010 and 0012.

## Requirements

From `python scripts/trace.py`: 141 requirements in `specs/`, 65 in finished specs, 0 untested.

| ID | Status | Test(s) |
|---|---|---|
| R-02.1 | done | `test_tasks::test_bad_tasks`, `test_tasks::test_too_many_classes_suggests_regression`, `test_tasks::test_odd_targets_are_explained` |
| R-02.2 | done | `test_tasks::test_three_ways_to_declare_a_task`, `test_tasks::test_horizon_and_text_shortcuts` |
| R-02.3 | done | `test_tasks::test_subtype_comes_from_the_target` |
| R-02.4 | done | `test_tasks::test_the_built_in_rubric`, `test_tasks::test_your_own_rubric`, `test_tasks::test_bad_rubrics`, `test_cli::test_the_other_task_options` |
| R-02.5 | done | `test_target::test_registered_checks`, `test_target::test_no_false_alarm`, `test_target::test_end_to_end` and 11 more |
| R-02.6 | done | `test_tasks::test_folds_respect_the_task`, `test_tasks::test_groups_remove_signal_that_only_names_the_group` |
| R-02.7 | done | `test_target::test_fifty_thousand_rows_take_under_a_minute` (slow) |
| R-02.8 | done | `test_cli::test_scan_with_a_task`, `test_cli::test_the_other_task_options` |
| R-02.9 | **partial** | `test_repository::test_release_workflow_is_safe`. The workflow is written and has never run. Publishing needs your go-ahead |

## Checks added or changed

All are version 1.0.0.

| Check ID | What it measures | Score mapping (good → bad) |
|---|---|---|
| `target.validity` | Rows without a target. Blocks when the target can't be used | missing rate 0 → 0.30 |
| `target.balance` | Class sizes | 50% rows in the smallest class 200 → 20, 50% evenness 0.90 → 0.40 |
| `target.distribution` | Long tails and one very common value, for numbers | 40% skewness 1 → 5, 30% kurtosis 3 → 30, 30% share of the commonest value 0.10 → 0.60 |
| `target.leakage` | How well each feature predicts the target alone. Blocks on a near-perfect one | number of suspects 0 → 3; 0.0 with a leak |
| `target.label_consistency` | Equal rows with different answers | share of rows 0.005 → 0.05 |
| `target.signal` | How well a quick model predicts rows it hasn't seen | AUC 0.85 → 0.55, or R² 0.60 → 0 |
| `target.learning_curve` | What the last doubling of the rows gained | 0.005 → 0.05 |
| `target.sample_sufficiency` | Rows for each feature | classes 20 → 2, numbers 50 → 5 (log) |

Also changed: one check below 0.30 turns a GO into CAUTION, and the report names it. Weights differ by
task. `?`, `#N/A` and similar text count as missing.

## Test results

| Environment | Result |
|---|---|
| Python 3.12, newest packages, with slow and network tests | 524 passed in 8 min 49 s, coverage 99% |
| Python 3.10, newest packages | 518 passed |
| Python 3.11, newest packages | 518 passed |
| Python 3.10, oldest allowed packages | 513 passed, 4 skipped. The lint test failed, because ruff wasn't installed there |

- `ruff` and `mypy --strict` are clean. The built wheel installs in an empty environment and scans Titanic with
  the same result.
- Speed with 50,000 rows × 50 features on this machine (limit 60 s): 35 s for classification and 35 s for
  regression when run alone, and 45 s and 41 s inside the full test run.

## Calibration

57 of 57 tests pass. One of them only just does: label noise against the overall score has a rank
correlation of exactly −0.9, which is the limit. It first failed, because the computer stored it as
−0.8999999999999998. I now round to 12 decimals. The limit is unchanged.

| Dataset | Overall | Verdict | Was (quality only) | Why |
|---|---|---|---|---|
| iris | 0.816 | GO | 0.907 GO | Small, and two strong petal measurements |
| wine | 0.857 | CAUTION | 0.878 GO | Two checks below 0.30: too few rows for 13 features |
| breast_cancer | 0.804 | CAUTION | 0.889 GO | Five features are suspects, so leakage scores 0. They're honest measurements |
| diabetes | 0.863 | CAUTION | 0.943 GO | The learning curve still rises steeply, so more rows would help |
| adult | 0.989 | GO | 0.996 GO | |
| titanic | 0.744 | CAUTION | 0.576 CAUTION | See the walkthrough |

Data that I broke on purpose:

| Variant | Overall | Verdict | Required |
|---|---|---|---|
| breast_cancer + a copy of the target | 0.490 | NO-GO | NO-GO |
| diabetes + a copy of the target | 0.490 | NO-GO | NO-GO |
| wine + shuffled labels | 0.719 | CAUTION, signal 0.00 | NO-GO or CAUTION, and below wine |
| iris + one class cut to 1% | 0.744 | CAUTION | NO-GO or CAUTION |
| adult + one class cut to 1% | 0.883 | GO, balance 0.50 | balance at most 0.8 |

Scores must fall as a flaw grows (−0.9 or stronger):

| Ladder | Check | Overall |
|---|---|---|
| wrong labels in wine, 0 to 40% | `target.signal` −0.975 | −0.900 |
| smaller minority class in breast_cancer, 50% to 1% | `target.balance` −0.986 | not required, and not steady |

The Phase 1 ladders and the five dirty and clean pairs still pass.

## Titanic against what we know

1,309 passengers and 14 columns. The target is `survived`. There's no file with corrections, but we know
what each column means.

| What we know | What Surveyor says | Verdict |
|---|---|---|
| `boat` is the lifeboat a passenger reached. 477 of the 500 survivors have one, and 9 of the 809 others. You can't know it before the outcome | Suspect: AUC 0.965 on its own. "Check when boat is recorded relative to the outcome" | **Right** |
| `body` is the number given to a recovered body. 121 of the dead have one, and no survivor does | Nothing. It covers too few people to reach the limit | **Missed** |
| Women and first class passengers survived more often | `sex` is the strongest honest feature (AUC 0.750). `pclass` is fourth | **Right** |
| 38% survived, so the classes are fairly even | Balance 1.00 | **Right** |
| Cabin and home town have many values for few people | 5.6 rows for each feature, which is low. 49.9% of rows in rare levels | **Right** |

With `boat`, the quick model reaches AUC 0.99, which is too good to be true. Without it, AUC falls to
0.86, and without `body` as well, to 0.84. Both columns have to go, and Surveyor finds one of them.

## Example output

The command in step 1 prints this (quality checks left out here):

```text
CAUTION  score 0.74  grade C  confidence 0.57
  pass    1.00  target.balance: 2 classes; the smallest has 500 rows (38.2%).
  pass    1.00  target.label_consistency: 0 rows (0.0%) share all features with a row that has a different target.
  warn    0.67  target.leakage: 1 feature to check. The best single feature, boat, reaches AUC 0.965.
  pass    0.99  target.learning_curve: AUC has nearly levelled off at 0.99: more rows of the same kind will probably change little.
  fail    0.45  target.sample_sufficiency: The smallest class has 500 rows for 89 encoded features: 5.6 for each. 20 or more is comfortable.
  pass    1.00  target.signal: A quick model reaches AUC 0.99, where 0.50 is guessing.
  pass    1.00  target.validity: 1,309 rows with a target; 0.0% have none.
```

From the JSON report:

```json
{
  "check_id": "target.leakage",
  "score": 0.6666666666666666,
  "severity": "warn",
  "blocking": false,
  "evidence": {
    "metric": "auc",
    "n_features_tested": 13,
    "n_suspect": 1,
    "top_features": [
      {"feature": "boat", "metric": 0.965176, "flag": "suspect"},
      {"feature": "sex", "metric": 0.749755, "flag": null}
    ]
  }
}
```

I looked at the HTML report in light and dark themes and at phone width.

## Deviations and decisions

No score formula, threshold or default differs from SPEC-02.

| ADR | Decision |
|---|---|
| [0015](../docs/adr/0015-what-holds-back-a-go.md) | Only checks with weight in the overall score can hold back a GO |
| [0016](../docs/adr/0016-checking-the-task.md) | Edge cases of a task, such as a time column that counts steps |
| [0017](../docs/adr/0017-folds-and-threads.md) | How rows are split when there are groups, and why several models are fitted at a time |

- The command line no longer lists checks that are for another task. The report still does.
- Testing found a Phase 1 bug, now fixed: `quality.outliers` failed on a numeric column that holds
  nothing but infinity.
- scikit-learn 1.9 fails when a column has no values in the training rows. Python 3.11 had that version,
  and the other environments didn't, so only that run showed it. Surveyor now fills such a column with a
  constant before fitting, which changes no result.
- The first full run missed the 60-second limit: 68 s, with the machine busy. Models were fitted one
  after another then. Now several are fitted at a time, which takes 35 s. Every calibration score is
  exactly as before.

## Proposals

New in this phase. The code follows the specs as they are, without these changes.

- [0014](../specs/proposals/0014-leakage-by-rank.md): compare ranks as well, so that a copy of a number
  with a long tail is found. Today an exact copy of such a target gets R² of 0.05 with 1,000 rows, where
  0.98 is the limit.
- [0015](../specs/proposals/0015-many-classes.md): grow fewer trees when there are many classes. With 30
  classes and 3,000 rows, two checks take 192 seconds.
- [0013](../specs/proposals/0013-outliers-on-a-log-scale.md): look for outliers on a log scale when a
  column has a long tail. This is the fix you wanted before 0009.

Still open from Phase 1: [0009](../specs/proposals/0009-outliers-skip-whole-numbers.md), on hold until
0013 is done, and [0011](../specs/proposals/0011-reference-datasets.md), the spec text for the reference
datasets.

## Known limitations and risks

- **Copies of the target can be missed** in regression, with a long tail or with fewer than about 600
  rows (proposal 0014).
- **Leakage is checked one column at a time.** Two columns that only give the answer together get
  through, and so does one that covers few rows, like `body`.
- **Strong, honest features look like leakage.** Three suspects bring the check to 0, and then the
  verdict can't be GO. `breast_cancer` shows it.
- **Shuffled labels still get 0.719 overall.** The signal check says 0.00 and the verdict is CAUTION, but
  the number alone looks fine, because clean data and balanced classes count too.
- **A flat learning curve scores 1.00 even when there's nothing to learn.**
- **Many classes are slow** (proposal 0015). I stopped a run with 200 classes before it finished.
- **The 60-second limit holds on this machine, an Apple M1 with 8 cores.** I haven't timed a slower
  laptop. The model checks now use every processor while they run.
- **Rows are split at random, not by time.** For data with a time order, the signal looks better than it
  is. Splits by time come in Phase 5.
- **Groups have to be named.** Surveyor suggests candidates in `surveyor profile`, but doesn't use them
  by itself.
- **The release workflow has never run**, so its first run may need a fix.

## Acceptance criteria not met

SPEC-02 asks for `0.1.0` on TestPyPI and then PyPI. That waits for you. The steps are in
[docs/releasing.md](../docs/releasing.md), and the first part needs your accounts.

## Questions for the reviewer

1. Proposal 0014: also compare ranks when looking for a copy? I recommend yes. Missing a copy is the
   most expensive mistake this check can make.
2. Proposal 0015: fewer trees with many classes? I recommend yes. I'd compare scores on real data with
   many classes first.
3. Proposal 0013: outliers on a log scale? I recommend yes.
4. Proposal 0011: accept the spec text for the reference datasets? I recommend yes. They're in place
   already, because you asked for them.
5. Publish 0.1.0? I recommend waiting until 0014 is in. If you agree, I'd build 0014 first, and you'd
   set up the two accounts in the meantime.
