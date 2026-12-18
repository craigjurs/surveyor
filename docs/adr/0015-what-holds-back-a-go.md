# ADR-0015: Which checks can hold back a GO

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-00 4.7 rule 7 says that a scored check below 0.30 keeps the verdict from being GO, and that the
report names it.

## Decision

- Only checks with weight in the overall score count. A check in a category that the rubric leaves
  out, or with a weight of 0, can't hold back a GO.
- `overall.held_back_by` lists the checks, and only when they alone turned a GO into CAUTION. It is an
  added field in report schema 1.2.

## Consequences

Someone who gives a check weight 0 in their own rubric also switches off this rule for it.
