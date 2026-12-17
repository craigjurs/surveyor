# Phase 0 review: Foundation

## Summary

The frame is built: check contract, registry, runner, scoring, configuration, JSON and HTML
reports, the `surveyor` command, the synthetic test kit, the calibration harness and the
traceability script. One placeholder check, `meta.row_count`, runs end to end. All 267 offline
tests pass locally on Python 3.12, coverage is 99%, and every SPEC-00 and SPEC-CAL requirement has
a test. CI has not run yet, because the workflow starts on pull requests. Three proposals need your
decision.

## Spec versions implemented

SPEC-00@1.2.1 and SPEC-CAL@1.0.0 (the harness and the Phase 0 entry). Proposal 0004 is implemented
ahead of approval, because two requirements can't be met without it.

## Requirements

From `python scripts/trace.py`: 140 requirements in `specs/`, 44 in this phase, 0 untested.

| ID | Status | Test(s) |
|---|---|---|
| R-00.1 | done | `test_repository::test_src_layout` |
| R-00.2 | done | `test_repository::test_distribution_name_and_command` |
| R-00.3 | done | `test_repository::test_python_versions_and_backend` |
| R-00.4 | done | `test_repository::test_core_dependencies`, `test_repository::test_import_needs_no_extra` |
| R-00.5 | done | `test_repository::test_types` |
| R-00.6 | done | `test_repository::test_lint` |
| R-00.7 | partial: workflow written, first run starts with the pull request | `test_repository::test_ci_covers_the_matrix` |
| R-00.8 | done | `test_registry::test_every_attribute_is_required`, `test_registry::test_bad_attributes_are_refused`, `test_registry::test_must_be_a_concrete_check_class` and 1 more |
| R-00.9 | done | `test_runner::test_result_helper_fills_the_contract`, `test_runner::test_built_in_checks_leave_the_data_alone` |
| R-00.10 | done | `test_registry::test_decorator_registers`, `test_registry::test_plugins`, `test_registry::test_a_real_entry_point_loads` |
| R-00.11 | done | `test_registry::test_bad_ids`, `test_registry::test_unknown_family_and_duplicates` |
| R-00.12 | done | `test_context::test_requirements`, `test_runner::test_skipped_checks_say_why`, `test_runner::test_enabled_and_disabled` |
| R-00.13 | done | `test_runner::test_an_exception_becomes_an_error_result`, `test_runner::test_error_results_and_logs_hold_no_cell_values`, `test_runner::test_broken_results_become_errors` and 2 more |
| R-00.14 | done | `test_runner::test_run_time_is_recorded` |
| R-00.15 | done | `test_runner::test_callbacks_fire_in_run_order` |
| R-00.16 | done | `test_registry::test_order_is_category_then_id`, `test_runner::test_callbacks_fire_in_run_order` |
| R-00.17 | done | `test_context::test_streams_depend_only_on_seed_and_name`, `test_report::test_adding_a_check_does_not_move_another_stream` |
| R-00.18 | done | `test_report::test_two_runs_are_byte_identical` |
| R-00.19 | done | `test_runner::test_an_exception_becomes_an_error_result`, `test_scoring::test_ramp_stays_in_unit_interval` |
| R-00.20 | done | `test_runner::test_severity_bands_come_from_the_configuration`, `test_runner::test_info_results_have_no_score`, `test_scoring::test_severity_bands` |
| R-00.21 | done | `test_scoring::test_category_score_uses_check_weights_and_skips_unscored`, `test_scoring::test_overall_renormalises_and_confidence_shows_what_is_missing`, `test_scoring::test_category_outside_the_rubric_is_reported_but_has_no_effect` and 4 more |
| R-00.22 | done | `test_report::test_committed_schema_is_current`, `test_report::test_reports_validate`, `test_report::test_json_round_trip` |
| R-00.23 | done | `test_evidence::test_rare_labels_are_merged`, `test_evidence::test_messages_lose_cell_values`, `test_report::test_no_cell_value_reaches_the_report` and 1 more |
| R-00.24 | done | `test_report::test_html_is_self_contained`, `test_report::test_html_content` |
| R-00.25 | done | `test_cli::test_scan_writes_both_reports`, `test_cli::test_scan_options` |
| R-00.26 | done | `test_cli::test_checks_list` |
| R-00.27 | done | `test_cli::test_explain` |
| R-00.28 | done | `test_agent_interface::test_fail_under_still_prints_the_report`, `test_cli::test_exit_codes` |
| R-00.29 | done | `test_synth::test_make_tabular`, `test_synth::test_make_tabular_options`, `test_synth::test_with_missing` and 4 more |
| R-00.30 | done | `test_benchmarks::test_committed_summary_matches_this_version` |
| R-00.31 | done | `test_trace::test_untested_requirement_fails`, `test_trace::test_complete_and_draft_specs_pass`, `test_trace::test_unknown_ids_in_tests_fail` and 1 more |
| R-00.32 | done | `test_agent_interface::test_one_json_document`, `test_agent_interface::test_every_command_takes_json`, `test_agent_interface::test_installed_command_keeps_the_streams_apart` |
| R-00.33 | done | `test_agent_interface::test_installed_command_keeps_the_streams_apart`, `test_agent_interface::test_scan_json_writes_files_only_when_asked`, `test_agent_interface::test_fail_under_still_prints_the_report` |
| R-00.34 | done | `test_agent_interface::test_errors`, `test_agent_interface::test_internal_errors`, `test_agent_interface::test_codes_in_the_spec_exist` |
| R-00.35 | done | `test_agent_interface::test_check_descriptions` |
| R-00.36 | done | `test_agent_interface::test_tasks` |
| R-00.37 | done | `test_agent_interface::test_schema_and_version` |
| R-00.38 | done | `test_runner::test_investigate_is_copied_and_defaults_to_empty` |
| R-CAL.1 | done | `test_benchmarks::test_manifest_parsing`, `test_benchmarks::test_bad_manifests` |
| R-CAL.2 | done | `test_benchmarks::test_filters`, `test_benchmarks::test_command_writes_the_results` |
| R-CAL.3 | done | `test_benchmarks::test_each_kind_of_test_can_pass_and_fail`, `test_benchmarks::test_errors_fail_the_run` |
| R-CAL.4 | done | `test_repository::test_ci_runs_the_offline_benchmark` |
| R-CAL.5 | done | `test_benchmarks::test_cache_checks_the_hash` |
| R-CAL.6 | done | `test_benchmarks::test_report_has_a_summary_and_the_changes` |

R-00.2 also asks for a name check before the first release. On 2026-12-17 PyPI had no project
called `data-surveyor` or `surveyor-ds`. Check again before 0.1.0.

## Checks added or changed

| Check ID | Version | What it measures | Score mapping |
|---|---|---|---|
| `meta.row_count` | 1.0.0 | Number of rows (placeholder, removed in Phase 1) | `ramp(n_rows, good=1000, bad=30)` |

## Test results

| Environment | Result |
|---|---|
| Python 3.12, newest dependencies, with `slow` tests | 267 passed in 17 s, coverage 99% |
| Python 3.10, newest dependencies, no matplotlib | 263 passed, 3 skipped (figures) |
| Python 3.11, newest dependencies, no matplotlib | 263 passed, 3 skipped (figures) |
| Python 3.10, oldest allowed direct dependencies, click below 8.2 | 265 passed, 1 skipped |

- Coverage counts `src/surveyor` without `cli/`, as the spec says. The floor is 85%.
- `ruff check`, `ruff format --check` and `mypy --strict` are clean.
- The built wheel installs in an empty Python 3.12 environment and `surveyor scan` works there.
- One test is marked `network` (an OpenML download). I haven't run it, and Phase 0 lists no network
  datasets.
- Surveying 1,000,000 rows × 51 columns took 1.9 s with two checks failing on purpose.

## Calibration

| Test | Result |
|---|---|
| iris:no_errors | pass |

| Dataset | Overall | Verdict | quality | other categories |
|---|---|---|---|---|
| iris | 0.124 | NO-GO | 0.124 | not measured |

Diff against the previous phase: none, this is the first run. The NO-GO is what the placeholder's
formula gives for 150 rows. SPEC-00 section 8 sets no score expectation yet.

## Example output

`surveyor scan tests/data/iris.csv --json`, trimmed:

```json
{
  "schema_version": "1.0",
  "surveyor_version": "0.0.1",
  "rubric_version": "0.1.0",
  "seed": 0,
  "task": {"type": "any", "target": null, "time": null, "text": null},
  "results": [
    {
      "check_id": "meta.row_count",
      "check_version": "1.0.0",
      "category": "quality",
      "score": 0.12371134020618557,
      "severity": "fail",
      "confidence": 1.0,
      "blocking": false,
      "summary": "The dataset has 150 rows and 5 columns.",
      "evidence": {"n_rows": 150, "n_columns": 5}
    }
  ],
  "overall": {
    "score": 0.12371134020618557,
    "confidence": 0.14285714285714285,
    "grade": "F",
    "verdict": "NO-GO",
    "blocking_failures": []
  }
}
```

To see the HTML report, run `surveyor scan tests/data/iris.csv` and open `surveyor-report.html`. I
looked at it in light and dark themes and at phone width.

## Deviations and decisions

- **Error messages are redacted** (proposal 0004). R-00.13 wants the message and R-00.23 forbids
  cell values. `privacy.redact_errors = false` gives the behaviour R-00.13 describes.
- **`Check` has one attribute and one helper more than SPEC-00 4.3**: `config_defaults` and
  `params()` (proposal 0004). R-00.35 needs them.
- **`jsonschema` is in the dev extra**, which 4.12 doesn't list (ADR-0009).
- **`TaskSpec` has `type`, `target`, `time` and `text`.** The requirement strings `target`, `time`
  and `text` need the last three.
- **Paths load CSV only.** SPEC-01 adds the other formats.
- **The spec bundle wasn't in the project folder.** The folder was empty, so I used the copy
  attached to the request.
- **Commit trailers:** removed from the first commit on your request. `main` and `specs-v1.3.0`
  were force-pushed, and the spec content is unchanged.

Decision records, in `docs/adr/`:

| ADR | Decision |
|---|---|
| 0001 | Random streams are keyed by a hash of the name |
| 0002 | The runner gives each check the severity bands |
| 0003 | How configuration sources combine |
| 0004 | Selected, skipped and disabled checks |
| 0005 | Shapes and file rules of `--json` output |
| 0006 | One place turns failures into exit codes |
| 0007 | Shape of a figure spec |
| 0008 | Column names, cells that can't be hashed, and empty data |
| 0009 | jsonschema for tests, Apache-2.0, ruff skips Markdown |
| 0010 | Which requirements `trace.py` enforces |

## Proposals

- [0004](../specs/proposals/0004-error-messages-and-check-settings.md): redact error messages and
  declare per-check settings. MINOR, implemented.
- [0005](../specs/proposals/0005-scoring-edge-cases.md): four gaps in the scoring rules. MAJOR by
  the versioning rules. Only the "nothing scored" answer is in the code.
- [0006](../specs/proposals/0006-name-clashes-and-schema-versions.md): `surveyor.checks()` and
  `surveyor.profile()` clash with package names, SPEC-02 needs a schema number, and `typer>=0.9`
  allows broken installs. Not implemented.

## Known limitations and risks

- **Redaction isn't airtight.** An unquoted value of one or two characters, or a value the library
  shortened, can stay in an error message.
- **Old typer with new click fails.** pip allows the pair. A fresh install isn't affected.
- **The fingerprint depends on the pandas version.** pandas 3 reads text as `str` and pandas 2 as
  `object`, so the same CSV gets two fingerprints.
- **The committed schema is tied to how pydantic writes it.** A future pydantic release could fail
  that test with no change on our side.
- **ruff warns that `PD901` no longer exists.** SPEC-00 4.12 asks for it, so I left it in.
- **CI doesn't test the oldest dependencies.** I did that by hand.
- **Self-review found one crash**, now fixed and tested: an exception with an unreadable message
  stopped the whole survey.

## Questions for the reviewer

1. Proposal 0004: is a redacted message right, or should an ERROR result show only the exception
   type?
2. Proposal 0005, point 3: should `--fail-under` fail when the verdict is INCOMPLETE? I recommend
   yes. Today a run with 30% crashed checks can pass the gate.
3. Proposal 0005, point 4: does `other` count towards confidence (seven categories) or not (six)?
4. Proposal 0006, point 1: are `list_checks()` and `profile_data()` acceptable names? Phase 1
   creates `surveyor.profile`, so I need this answer first.
5. Is Apache-2.0 the licence you want?

## Changes after review

None yet.
