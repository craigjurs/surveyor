# Phase 1 review: Profile and quality

## Summary

Surveyor now reads real files, works out what each column holds, and runs seven data quality checks.
The placeholder check is gone. All 434 tests pass, coverage is 99%, every SPEC-01 requirement has a
test, and all 32 calibration tests pass. Testing turned up two blind spots in the spec's own rules
(proposals 0009 and 0010), and real data showed a third (0007), and I've left the rules as written until you decide.

## What to check and why

You don't need to read the code. These five steps take about 15 minutes and cover what the tests
can't judge.

1. **Compare it with an answer key.** Run `python -m benchmarks.reference hospital` and read it next to
   [Hospital against its answer key](#hospital-against-its-answer-key) below. Does Surveyor point at
   the columns with errors, and is it wrong anywhere? *Why:* this file has 509 known errors, so you
   don't have to guess. If you have a file of your own that you know well, scan that too.
2. **Run `surveyor profile data/reference/hospital/dirty.csv` and read the TYPE column.** Is a code listed as a number,
   or a date as text? *Why:* every check depends on these types, so a wrong one leads to wrong
   findings.
3. **Read one check page and one concept page**, for example
   [duplicates](../docs/concepts/duplicates.md). Would a colleague who isn't a statistician follow
   it? *Why:* plain language is a goal of the project, and no test measures it.
4. **Look at the verdicts in the dirty and clean table** under [Calibration](#calibration). Would you
   have made the same call? *Why:* it's a judgement about what GO should mean, and that's yours to
   make.
5. **Answer the questions at the end.** *Why:* five proposals wait for a yes or no.

On the pull request page, also check that the CI checks are green.

## Spec versions implemented

SPEC-01@1.1.0, SPEC-00@2.0.0 and the Phase 1 entries of SPEC-CAL@1.0.0. Proposals 0004, 0005 and
0006 are accepted and in the specs.

## Requirements

From `python scripts/trace.py`: 140 requirements in `specs/`, 56 in finished specs, 0 untested.

| ID | Status | Test(s) |
|---|---|---|
| R-01.1 | done | `test_io::test_every_format_gives_the_same_data`, `test_io::test_a_frame_passes_through`, `test_io::test_excel_sheet` |
| R-01.2 | done | `test_io::test_unsupported_formats_list_the_supported_ones`, `test_io::test_a_missing_extra_is_named` |
| R-01.3 | done | `test_io::test_repeated_names_get_suffixes_and_a_warning`, `test_io::test_json_values_are_not_converted`, `test_cli::test_scan_shows_loading_warnings` and 1 more |
| R-01.4 | done | `test_profile::test_inferred_types`, `test_profile::test_every_type_is_covered`, `test_profile::test_counts` |
| R-01.5 | done | `test_profile::test_overrides`, `test_profile::test_bad_overrides`, `test_cli::test_bad_schema_overrides` |
| R-01.6 | done | `test_profile::test_the_report_holds_the_profile`, `test_report::test_reports_from_schema_1_0_still_load` |
| R-01.7 | done | `test_quality::test_ladders`, `test_quality::test_missing_metrics_and_score`, `test_quality::test_outlier_rules` and 6 more |
| R-01.8 | done | `test_quality::test_registered_checks` |
| R-01.9 | done | `test_profile::test_a_million_rows` (slow) |
| R-01.10 | done | `test_quality::test_no_false_alarm`, `test_quality::test_planted_flaws_are_found` and 2 more |
| R-01.11 | done | `test_profile::test_candidates`, `test_profile::test_target_names`, `test_cli::test_profile_matches_the_python_function` and 1 more |
| R-01.12 | done | `test_profile::test_profile_masks_labels`, `test_profile::test_a_million_rows` (slow) |

## Checks added or changed

All are version 1.0.0. `meta.row_count` is removed.

| Check ID | What it measures | Score mapping (good → bad) |
|---|---|---|
| `quality.missing` | Empty cells, mostly empty columns, and columns that predict gaps | 60% cell rate 0.02 → 0.30, 40% share of columns over half empty 0 → 0.50 |
| `quality.duplicates` | Repeated rows, with and without IDs and time | larger rate, 0.01 → 0.20 |
| `quality.outliers` | Values far from the median | mean rate, 0.01 → 0.10 |
| `quality.constant` | Columns where one value fills 99% of rows | share of columns, 0 → 0.30 |
| `quality.cardinality` | Columns with too many or too rare levels | 50% share of columns 0 → 0.5, 50% rows in rare levels 0.02 → 0.30 |
| `quality.types` | Numbers stored as text, mixed content, inconsistent spelling | share of columns, 0 → 0.30 |
| `quality.size` | Rows, and rows per feature. Blocks below 30 rows | 50% rows 1000 → 50, 50% rows per feature 50 → 5 (log) |

## Test results

| Environment | Result |
|---|---|
| Python 3.12, newest packages, with slow and network tests | 434 passed, coverage 99% |
| Python 3.10, newest packages | 431 passed |
| Python 3.11, newest packages | 431 passed |
| Python 3.10, oldest allowed packages | 426 passed, 4 skipped. The lint test failed, because ruff wasn't installed there |

- `ruff` and `mypy --strict` are clean. The built wheel installs in an empty environment and scans a
  file.
- Speed on this machine, for 1,000,000 rows × 50 columns: types for an all-number table in 1.9 s
  (limit 30 s), `profile` on a mixed Parquet file in 4.3 s (limit 10 s), a full survey in 20 s.

## Calibration

32 of 32 tests pass. Clean, well-known datasets must score at least 0.8 on quality.

| Dataset | Quality | Verdict | Required |
|---|---|---|---|
| iris | 0.907 | GO | ≥ 0.8 |
| wine | 0.878 | GO | ≥ 0.8 |
| breast_cancer | 0.889 | GO | ≥ 0.8 |
| diabetes | 0.943 | GO | ≥ 0.8 |
| adult (network) | 0.996 | GO | no errors |

The ladders add more and more of one flaw to `wine`. The score must fall as the flaw grows
(Spearman −0.9 or stronger).

| Ladder | Check | Overall |
|---|---|---|
| missing, 0 to 50% | −0.986 | −1.000 |
| duplicates, 0 to 30% | −0.986 | −0.986 |
| outliers, 0 to 15% | −0.986 | −0.986 |

Change since Phase 0: iris goes from NO-GO (0.124, the placeholder) to GO (0.907).

Real data with known errors, in [`data/reference/`](../data/reference/README.md). The clean file should
score higher:

| Dataset | Dirty | Clean | |
|---|---|---|---|
| hospital | 0.753 CAUTION | 0.869 GO | as it should be |
| flights | 0.703 CAUTION | 0.938 GO | as it should be |
| beers | 0.716 CAUTION | 0.805 GO | as it should be |
| tax | 0.778 CAUTION | 0.841 GO | as it should be |
| movies | 0.770 CAUTION | 0.713 CAUTION | **the wrong way round** |

`movies` fails because the dirty file hides a column from the outlier check. Its vote counts are text,
such as `12,345`. As numbers they have a long tail, and 24% of them count as outliers. The benchmark
tests `movies` on `quality.types` only, where the clean file wins, 1.00 to 0.41.

`titanic` gets CAUTION (0.576), mostly for rare levels, missing values and mixed columns.

## Hospital against its answer key

1,000 rows and 20 columns. In 17 columns, someone replaced letters and digits with `x`: 509 wrong
cells. Surveyor reports on columns, not on single cells.

| What the answer key says | What Surveyor says | Verdict |
|---|---|---|
| `provider_number`, `zip` and `phone`: 92 wrong cells, such as `1xx19` | Numbers stored as text | **Right** |
| 12 text columns, such as `city` with `birminghxm`: 355 wrong cells | Rare levels, more than in the clean file. It never says "typo" | **Partly.** The right columns, for a vaguer reason |
| `state`: `xl` for `al`, 26 wrong cells | Nothing. The wrong value is too frequent to count as rare | **Missed** |
| `measure_name`: 36 wrong cells in long sentences | Nothing. It's read as free text, and text checks come in Phase 6 | **Missed** |
| No wrong numbers in `provider_number`, `zip` and `phone`, apart from the `x` cells | 2 to 6% outliers | **False alarm.** They're codes, not amounts |
| `address_2` and `address_3` say `empty` in every row, in the clean file too | One value in every row. Not counted as missing | **Right**, though "missing" would be better |

The clean file gets GO, with two findings left that are true of it: columns with one value, and
columns with many levels.

## Example output

`surveyor scan adult.csv`, the census data from OpenML (48,842 rows, 15 columns):

| Category | Score | Confidence |
|---|---|---|
| quality | 0.996 | 1.00 |
| target, coverage, information, temporal, text, other | not measured | n/a |

The three lowest checks. Only the first is below 1:

| Check | Score | Finding |
|---|---|---|
| `quality.outliers` | 0.97 | 1.2% of the values in `fnlwgt` are outliers. It's the only column checked (proposal 0009) |
| `quality.missing` | 1.00 | 0.9% of cells, in 3 columns. `occupation` is empty when `workclass` is |
| `quality.duplicates` | 1.00 | 52 repeated rows (0.1%) |

`surveyor profile` lists `class`, the real target, among its suggestions. It also lists `workclass`,
because the name contains "class". From the JSON report:

```json
{
  "check_id": "quality.missing",
  "score": 1.0,
  "severity": "pass",
  "summary": "0.9% of the cells are missing, in 3 of 15 columns.",
  "evidence": {
    "cell_rate": 0.00882437,
    "row_rate": 0.0741165,
    "informative_pairs": [
      {"column": "occupation", "related_to": "workclass", "measure": "cramers_v", "value": 0.999935}
    ]
  }
}
```

I looked at the HTML report in light and dark themes and at phone width.

## Deviations and decisions

No score formula, threshold or default differs from SPEC-01. Two name and text patterns are read more
narrowly than written, because the literal version misfires: see ADR-0012 and ADR-0013.

| ADR | Decision |
|---|---|
| [0011](../docs/adr/0011-reading-files.md) | Semicolon files named `.csv`, long lines, how the encoding is recorded |
| [0012](../docs/adr/0012-type-inference-edges.md) | Columns the type rules don't cover. "Leading zero" means a zero followed by a digit, so `0.53` stays a number |
| [0013](../docs/adr/0013-column-candidates.md) | `y` counts as a target name only as a separate word |
| [0014](../docs/adr/0014-rows-are-renumbered.md) | Checks see rows numbered from 0 |

## Proposals

- [0007](../specs/proposals/0007-missing-value-markers.md): Excel's `#N/A` and ten other markers
  aren't read as missing, because the spec's list is shorter than its description. Nor is `?`: for the
  original census file, the report says that no values are missing, and 4,262 are. I'd accept it.
- [0008](../specs/proposals/0008-databricks-skill-install.md): install the skills into Databricks
  from a laptop. This is the one you asked for, and nothing is built. The specs already cover
  installing from inside a Databricks notebook. The proposal adds uploading from your own machine, and
  waits with Unity Catalog: that feature is in Beta, and the Databricks docs don't say that Genie Code
  loads skills from it.
- [0009](../specs/proposals/0009-outliers-skip-whole-numbers.md): in large files, ages, hours and
  other whole numbers skip the outlier check.
- [0010](../specs/proposals/0010-exported-row-numbers.md): row numbers left by a pandas export hide
  every duplicate. A file with 25% duplicates scores 1.00. I'd accept this one first.

- [0011](../specs/proposals/0011-reference-datasets.md): the spec text for the reference datasets. You
  asked for the data, so it's in already.
- [0012](../specs/proposals/0012-one-very-low-check-blocks-go.md): one very low check keeps the verdict
  from being GO. You agreed to the rule, and it's built in Phase 2.

## Known limitations and risks

- **The score is only about quality so far.** A GO doesn't say that the data can answer your
  question. Confidence stays at 0.17 until other categories arrive.
- **One bad check moves the overall score little**, because quality is an average of seven.
- **The outlier check is strict about columns where most values are equal**, and silent when half or
  more are identical and the rest are common.
- **Types are guesses.** A store number looks like an amount. Overrides exist for that.
- **Number codes get outlier findings.** ZIP codes and phone numbers do in `hospital`.
- **A long tail counts as outliers**, so cleaning a file can lower its score, as in `movies`.
- **Typos aren't named as typos.** They show up as rare levels.
- **Near-duplicates aren't found**, only exact repeats.
- **`latin-1` never fails**, so a file in another old encoding loads with wrong accents and a warning.
- **The Databricks proposal rests on documentation alone.** I have no workspace to try it in.

## Questions for the reviewer

1. Proposal 0010: treat exported row numbers as an ID? I recommend yes.
2. Proposal 0007: use the full list of missing-value markers, and `?`? I recommend yes.
3. Proposal 0009: check whole-number columns for outliers too? I now lean towards waiting. It would
   lower adult's outlier score from 0.97 to 0.67, mostly because of people who don't work about 40
   hours, and `movies` shows that the check is already hard on long tails. I'd fix that first.
4. Proposal 0008: accept the laptop upload for milestone S1, and leave Unity Catalog until it is out
   of Beta? I recommend yes to both.
5. Can 25% duplicate rows still end in GO? **Answered:** no. One check below 0.30 will cap the verdict
   at CAUTION, from Phase 2 on. The text is in
   [proposal 0012](../specs/proposals/0012-one-very-low-check-blocks-go.md).
6. Proposal 0011: accept the spec text for the reference datasets? I recommend yes.

## Changes after review

- Added the reference datasets, the answer-key comparison and 17 calibration tests, at your request.
  No check, score or default changed. Rule 10 of the build instructions says not to commit data
  downloads, so `data/reference/` is an exception you asked for: 1.5 MB, with its sources and licences
  in its README.
- Fixed a crash that the flights data found: with pandas 2.0, a time such as `Thu 20:00` stopped the
  whole survey.
- Removed an empty gap before the heading of the columns table in the HTML report.
