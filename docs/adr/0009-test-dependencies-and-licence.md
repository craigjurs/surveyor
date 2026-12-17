# ADR-0009: jsonschema for tests, and Apache-2.0

**Status:** Accepted
**Date:** 2026-12-17

## Context

SPEC-00 section 7 requires every report to validate against the shipped schema, and the dev extra
in 4.12 has no validator. The repository had no licence.

## Decision

Add `jsonschema` to the dev extra only. Use Apache-2.0, as SPEC-00 section 11 says. Ruff skips
Markdown files, because ruff 0.17 reformats code blocks in them and would rewrite the specs. The
schema comparison test needs pydantic 2.10 or later, since older versions write the same schema in
another form.

## Consequences

Core dependencies don't change. The owner can change the licence before the first release.
