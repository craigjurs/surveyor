---
proposal: 0004
title: Redact error messages, and declare per-check settings
affects: [SPEC-00@1.2.1, R-00.8, R-00.13, R-00.23, R-00.35]
status: Proposed
date: 2026-12-17
---
## Problem

**A. Two requirements conflict.** R-00.13 puts the exception message in the report. R-00.23 says a
report never contains raw cell values from text or identifier columns. Library messages often quote
the data. This one came from `Series.astype(float)` during Phase 0 tests:

    ValueError: could not convert string to float: 'Jane Doe'

Both rules can't hold for that message.

**B. The check contract has no place for settings.** R-00.35 returns each check's "config keys with
defaults", and 5.2 allows `[checks."<id>"]` overrides with unknown keys rejected. SPEC-00 4.3 gives
no attribute where a check declares those keys.

## Proposed change (exact new text or formula)

1. Add to R-00.13: "Cell values in the message are replaced by `<redacted>`: first every text or
   whole-number cell value of three or more characters, then any other quoted text that is not a
   column name. The DEBUG log has the redacted message and the stack frames."
2. Add to 5.2 under `[privacy]`: `redact_errors = true`, "Set to false only while you debug a check
   on data you may share."
3. Add to 4.3: `config_defaults: ClassVar[Mapping[str, JSONValue]] = {}`, "Settings this check
   accepts, with defaults", and the helper `params(ctx) -> dict`, "defaults overlaid with the user's
   values."

Phase 0 implements all three, because R-00.23 and R-00.35 can't be met without them. Part A is
behind `privacy.redact_errors`, as the build instructions ask. Part B only adds to the contract.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR. Part A changes only messages that broke R-00.23. Part B adds optional members.

## Evidence (test output, calibration numbers, references)

- `test_no_cell_value_reaches_the_report` (hypothesis) found a leak in the first version of the
  redaction, for a value that itself contained a quote mark. The order in point 1 fixes it.
- Limit: a message that holds a one- or two-character value, or a changed form of a value (cut
  short, or in lower case), with no quotes around it isn't caught. Dropping the message and keeping
  only the exception type would be airtight, but would make reports much harder to act on.
