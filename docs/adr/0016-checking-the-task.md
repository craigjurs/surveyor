# ADR-0016: How the task is checked against the data

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-02 4.1 lists the rules for a task but leaves some cases open.

## Decision

- A regression target stored as text is read as numbers inside the target checks only. The data stays
  as it is, so `quality.types` still reports the problem. At least 90% of the values must be numbers,
  the same limit as in SPEC-01 4.2.
- A time column may hold dates or numbers, because many series count steps.
- A column can't have two roles, except that a text column may also be something else.
- Classification on a measured number with up to 1,000 distinct values runs, with a warning that
  regression may fit better.
- Labels that read the same, such as `1` and `1.0`, are one class.
- `target.validity` blocks only for the four reasons in the spec. A low score from 30% to 50% missing
  targets is a FAIL that doesn't block. `target.leakage` works the same way.
- In regression, a group of equal rows is in conflict when its own spread is above 0.1.

## Consequences

`target.validity` can't see a target with one class, because `survey()` rejects it first. The rule
stays in the check for anyone who runs it another way.
