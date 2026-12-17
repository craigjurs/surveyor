# ADR-0013: How profile suggests columns

**Status:** Accepted
**Date:** 2026-12-17

## Context

R-01.11 gives a pattern for target names that includes a bare `y`, and describes groups as values
that "repeat across many timestamps".

## Decision

- `y` counts only as a separate word. As written, the pattern would match `country` and `salary`.
- Identifiers, constants and empty columns are never suggested as a target.
- A group column's typical value appears at 10 or more different times. Whole-number columns
  qualify if their name looks like an ID, such as `store_id`.
- Without a time column there are no group suggestions.

## Consequences

The suggestions are hints, so a wrong one costs a glance. 10 is a judgement call with no data behind
it.
