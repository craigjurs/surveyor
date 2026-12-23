# Phase 3 plan: coverage

Spec: `specs/03-coverage.md` 1.0.0. Release 0.2.0.

## Order of work

1. `coverage/space.py`: the shared coverage space (scaling, principal components, the way back to
   original units). `coverage/geometry.py`: Sobol probes, the ruler, the outline, hole regions.
2. Seven checks in `checks/coverage/`, and the `[coverage]` settings.
3. Generators `with_hole` and `with_cluster`.
4. `reference=` for a path or a table as well as a frame, and `--reference` on the command line.
5. Tests of SPEC-03 section 7, the speed test of R-03.7.
6. A trial on the reference datasets before anything is fixed in tests or calibration.
7. Six concept pages, four playbooks, the check pages, the skills.
8. Calibration entries and a new summary.
9. Not from SPEC-03, agreed with the owner for this pull request: single files in a volume in the
   Databricks guide, and a proposal for document folders in volumes (Phase 6).

## Spec questions

Step 6 changed the plan. The method as written finds every planted flaw and raises false alarms on
most real tables. Each cause has a proposal with numbers, and each fix is a setting.

| Proposal | Subject |
|---|---|
| 0021 | Numeric columns with few values, mostly missing, or filled by one value stay out of the space |
| 0022 | `coverage.discrepancy` is shown and has weight 0 |
| 0023 | Long-tailed columns on a log scale, and a ruler no shorter than a whole-number step |
| 0024 | The outline at 5% and 95% |
| 0025 | The 5D hole test and the two degraded variants can't be met as written |
| 0026 | The holes figure shows filled areas, not rows (R-00.23) |
| 0027 | Document folders in volumes, Office documents, code and YAML (Phase 6) |

Smaller readings are in ADR-0020.

- The header of SPEC-03 depends on `SPEC-01@^4` and `SPEC-02@^2`. Those specs are at 2.0.0 and
  1.1.0. I read it as a slip in the header.
- 4.4.4 says "low weight" and gives none (proposal 0022).
- 4.1 doesn't say what happens to a numeric column whose clipped range is zero. It is dropped and
  listed.

## Not in this phase

- No tuning of anchors. SPEC-03 section 11 leaves that to calibration, and I change no anchor to
  make a test pass.
- The skill evaluation with a model costs money. I ask before I run it.
