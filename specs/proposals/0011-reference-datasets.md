---
proposal: 0011
title: Keep reference datasets with known errors in the repository
affects: [SPEC-CAL@1.0.0, specs/BUILD_AGENT_PROMPT.md]
status: Accepted
date: 2026-12-17
---
## Problem

The calibration datasets are clean, and the flaws in the ladders are ones we make ourselves. Nothing
tests Surveyor on real errors where the right answer is known. The owner asked for standard reference
datasets in the repository, for use in every phase.

Two rules are in the way. SPEC-CAL 4.1 lists the allowed sources, and these aren't among them. Rule 10
of the build instructions says "never commit data downloads", and that caches live outside the
repository.

## Proposed change (exact new text or formula)

SPEC-CAL 4.1, new bullet: "Reference datasets in `data/reference/`: `hospital`, `flights`, `beers`
and `titanic` in git, and `movies`, `tax` and `adult` downloaded by `python -m benchmarks.reference`.
`datasets.toml` records each address and SHA-256, and `README.md` each licence. In the manifest,
`source = "reference:hospital/dirty.csv"`."

SPEC-CAL 4.4, phase 1: add "the clean file of `hospital`, `flights`, `beers` and `tax` scores above
the dirty one on quality, and that of `movies` on `quality.types`; `titanic` and `adult_raw` without
errors". Later phases add expectations for the same datasets where they fit.

Build instructions, rule 10: add "The small reference datasets in `data/reference/` are the exception.
A new one needs a licence that allows it and the owner's agreement."

**What Phase 1 does now:** all of the above is in place, because the owner asked for it. The text of
the specs is unchanged until this proposal is accepted.

## Version impact (MAJOR / MINOR / PATCH and why)

MINOR for SPEC-CAL: it adds datasets and tests, and changes none.

## Evidence (test output, calibration numbers, references)

| Pair | Quality, dirty | Quality, clean |
|---|---|---|
| hospital | 0.753 | 0.869 |
| flights | 0.703 | 0.938 |
| beers | 0.716 | 0.805 |
| tax | 0.778 | 0.841 |
| movies | 0.770 | 0.713 |

`movies` goes the wrong way. In the dirty file the vote counts are text, such as `12,345`. Once they
are numbers, their long tail counts as 24% outliers, and `quality.outliers` falls from 0.99 to 0.
