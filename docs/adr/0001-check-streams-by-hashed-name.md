# ADR-0001: Random streams are keyed by a hash of the name

**Status:** Accepted
**Date:** 2026-12-17

## Context

R-00.17 asks for child generators from `SeedSequence(seed).spawn()` keyed by a stable hash of the
check ID. `spawn()` itself numbers children 0, 1, 2 and takes no key.

## Decision

Build the child directly with `SeedSequence(seed, spawn_key=<four 32-bit words of
SHA-256(name)>)`. This is the object `spawn()` would make, with the position replaced by the hash.
`rng_for(name)` returns a new generator at the start of the stream on every call.

## Consequences

Adding a check never moves another stream. A check that calls `rng_for(self.id)` twice gets the
same numbers twice, so it must keep the generator or use a second name. One test pins two draws,
so a change to this rule can't go unnoticed.
