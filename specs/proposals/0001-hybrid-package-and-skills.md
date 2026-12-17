---
proposal: 0001
title: Hybrid architecture - a measurement package plus an agent skill suite
affects: [SPEC-INDEX@1.0.0, SPEC-00@1.0.0, SPEC-01@1.0.0, SPEC-07@1.0.0, SPEC-08@1.0.0]
status: Accepted
date: 2026-12-13
---

## Problem

The 1.0.0 specs build Surveyor as a package only, with a chat tutor (SPEC-07) and an app
(SPEC-08) on top. A package gives reproducible, comparable, calibratable scores, but it cannot
adapt to messy inputs, dig into a specific problem, or explain results in the user's context.
An agent with skills can do those things, but agent-written code differs from run to run, so it
cannot be trusted to produce a stable score.

## Proposed change

Split Surveyor into two layers with a clear boundary.

1. **The instrument (package `data-surveyor`).** Every number that someone will compare, gate on
   or calibrate: checks, scores, rubric, verdicts, report. Unchanged in scope from SPEC-00 to
   SPEC-06, plus a machine-friendly agent interface (SPEC-00 section 4.14, SPEC-01 `profile`).
2. **The technician (skill suite).** Deciding what to measure and what a result means: framing
   the task, preparing messy data into the package's inputs, running the package, interpreting
   the report, investigating flagged problems with ad hoc analysis, and planning fixes.
   Specified in SPEC-07 2.0.0, which replaces the chat tutor.

**The number rule** (binding on every skill): if a value is a Surveyor score, grade, verdict or
check metric, it must come from the package's report, quoted exactly. Skills may compute other
numbers during investigation, but must label them as exploratory and never present them as, or
use them to change, a Surveyor score.

### Changes per spec

| Spec | Change | New version |
|---|---|---|
| SPEC-INDEX | Describe the two layers and the number rule; update the spec list | 1.1.0 (MINOR) |
| SPEC-00 | Add agent interface requirements R-00.32 to R-00.38 (JSON CLI output, error JSON, `tasks` and `schema` commands, `investigate` hints on checks) | 1.1.0 (MINOR) |
| SPEC-01 | Add `surveyor profile` command (R-01.11, R-01.12) | 1.1.0 (MINOR) |
| SPEC-07 | Replace the chat tutor with the skill suite; becomes cross-cutting from the end of Phase 2 | 2.0.0 (MAJOR) |
| SPEC-08 | App becomes optional, for people who do not use an agent; HTTP service stays optional | 1.1.0 (MINOR: scope and status only, no behaviour change) |
| Build agent prompt | New phase flow: skill milestone S1 after Phase 2; each later phase adds its skill content; Phase 7 hardens and evaluates the suite | - |

## Version impact

SPEC-07 is MAJOR because its deliverable changes completely. The other changes are additive.

## Evidence

Design discussion with the owner on 2026-12-13: reproducibility, comparability and calibration
need fixed code; adaptability, investigation and explanation suit agents. The tutor's grounding
and privacy goals carry over into the skills as hard rules and as evaluation criteria.

## Decision

Accepted by the owner on 2026-12-13.
