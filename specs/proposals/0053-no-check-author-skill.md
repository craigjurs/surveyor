---
proposal: 0053
title: The suite has three skills; surveyor-check-author is not built
affects: [SPEC-07@2.2.0, sections 2, 3 (R-07.6, R-07.13), 4.2, 4.5 and 4.7]
status: Accepted
date: 2026-12-28
---
## Problem

SPEC-07 lists a fourth skill, `surveyor-check-author`, for Phase 7: an agent writes a check for
a team's own rule as a plugin package. It was built for the Phase 7 review. At the review the
owner had not asked for it, saw no use for it now, and decided on 2026-12-28: "Skip the author
skill".

The skill also opened a question the specs do not answer: how much a check from a plugin counts
in the score. Without the skill, that question does not need an answer in this phase.

## Proposed change (exact new text or formula)

> **SPEC-07 section 2 and 4.2.** The suite has three skills: `surveyor-survey`,
> `surveyor-interpret` and `surveyor-investigate`. The subsection on `surveyor-check-author` is
> removed.
>
> **R-07.6.** The suite contains the three skills in section 4.2.
>
> **R-07.13.** The plugin manifest bundles the three skills.
>
> **4.5 and 4.7.** The folder `surveyor-check-author/` and the Phase 7 deliverable of that name
> are removed. The other Phase 7 deliverables stay.

## What does not change

A check from a plugin still registers through the `surveyor.checks` entry point (SPEC-00), and
`surveyor.testing` still has the kit to test one. Only the skill that guides an agent through
it is left out.

## Alternatives

- Keep the skill and decide the weight of a plugin check. Rejected by the owner.
- Keep the skill outside the package, as an example. Not asked for; it can come back with a new
  proposal.
