# ADR-0004: Selected, skipped and disabled checks

**Status:** Accepted
**Date:** 2026-12-17

## Context

The 25% error rule counts "selected checks", and R-00.12 records checks that don't apply as
SKIPPED.

## Decision

Selected means enabled and applicable to the task. A selected check with an unmet requirement
still counts. A check for another task is recorded as SKIPPED and doesn't count. A check turned
off by `enabled` or `disabled` isn't recorded at all. The start and end callbacks fire for every
recorded check, including skipped ones.

## Consequences

Checks for other tasks can't dilute the error rule. A reader learns that a check was turned off
from the config digest, not from the result list.
