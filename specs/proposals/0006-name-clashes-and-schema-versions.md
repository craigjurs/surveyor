---
proposal: 0006
title: Name clashes, report schema numbers and the typer floor in later phases
affects: [SPEC-00@1.2.1, SPEC-01@1.1.0, SPEC-02@1.0.0, SPEC-05@1.0.0, SPEC-06@1.0.0, SPEC-09@2.0.0, R-00.4, R-09.21]
status: Proposed
date: 2026-12-17
---
## Problem

None of this blocks Phase 0. Point 1 needs an answer before Phase 1, when `profile` gets its name.

1. **Functions and packages share names.** R-09.21 asks for `surveyor.checks()` and
   `surveyor.profile()`. SPEC-00 4.1 has a package `surveyor/checks/`, and SPEC-01 4.2 has a module
   `surveyor.profile` (`surveyor.profile.infer_schema`). In Python both live in the same attribute:
   importing the submodule replaces the function, so which one a user gets depends on import order.
2. **SPEC-02 changes the report without a new schema number.** Phase 0 has a minimal `TaskSpec`
   (`type`, `target`, `time`, `text`). SPEC-02 adds `subtype`, `groups`, `horizon` and more to
   `report.task`, yet its section 6 says "No other schema changes". SPEC-00 4.8 asks for a minor
   bump on every additive change. The numbers already planned are 1.1 (SPEC-01), 1.2 (SPEC-05) and
   1.3 (SPEC-06).
3. **`typer>=0.9` allows installs that fail.** typer 0.9 to 0.12 with click 8.5 fails as soon as
   the command starts, and typer 0.16 with click 8.5 fails on usage errors. The fault is between
   typer and click. A fresh install gets the newest typer and works; an environment that pins an
   old typer may not.

## Proposed change (exact new text or formula)

1. R-09.21: rename the two functions to `surveyor.list_checks()` and `surveyor.profile_data()`.
   CLI command names stay. (The other option is to rename the modules, which moves the public path
   for third-party checks.)
2. SPEC-02 section 6: "Report schema 1.2 (additive): `report.task` holds the full `TaskSpec`."
   SPEC-05 becomes 1.3 and SPEC-06 becomes 1.4.
3. R-00.4: `typer>=0.20`.

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-09 MAJOR (renamed public functions, not built yet). SPEC-02, SPEC-05 and SPEC-06 MINOR
(schema numbers). SPEC-00 MINOR (dependency floor).

## Evidence (test output, calibration numbers, references)

CLI integration tests (33) on Python 3.10, by typer and click version:

| typer | click | Result |
|---|---|---|
| 0.12.5 | 8.5.1 | 32 fail |
| 0.16.0 | 8.5.1 | 2 fail |
| 0.20.0 | 8.5.1 | all pass |

typer 0.9.0 with click 8.5.1 fails the same way as 0.12.5. With click below 8.2 it works, and the
Phase 0 suite passes on that pair.
