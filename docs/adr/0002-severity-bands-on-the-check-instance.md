# ADR-0002: The runner gives each check the severity bands

**Status:** Accepted
**Date:** 2026-12-17

## Context

`Check.result()` sets the severity from the score, and `pass_at` and `warn_at` are configurable,
but `result()` doesn't receive the context.

## Decision

The runner sets two private attributes on the check instance before it calls `run()`. The defaults
are 0.80 and 0.50, so a check used alone still works.

## Consequences

The public contract stays as written in SPEC-00 4.3. A check object belongs to one survey and must
not be shared between threads.
