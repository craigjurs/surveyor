---
proposal: 0031
title: Redundancy of a pair with a category column is measured against that column's entropy
affects: [SPEC-04@1.0.0 (now 1.1.0), section 4.3 info.redundancy, section 5]
status: Accepted
date: 2026-12-23
---
## Problem

`info.redundancy` groups features whose Linfoot coefficient `sqrt(1 - exp(-2 I))` is above 0.90.
That coefficient was made for continuous columns, where mutual information `I` has no upper
limit. A category column can't share more than its own entropy. For a yes/no column with equal
shares that is ln 2 = 0.693 nats, and the coefficient of a perfect copy is
`sqrt(1 - exp(-1.386))` = 0.866. So an exact copy of a yes/no column can never reach the
threshold of 0.90, and the check misses the plainest case of redundancy.

## Proposed change (exact new text or formula)

SPEC-04, `info.redundancy`:

> The strength of a pair is from 0 to 1. For two continuous features it is the Linfoot
> coefficient. For a pair with a discrete feature it is `I / H(discrete feature)`, the share of
> that feature's entropy that the other one explains. For two discrete features it is
> `I / min(H_a, H_b)`. Values above 1 from estimation error are cut to 1.

Section 5 gets `discrete_strength = "share_of_entropy"` (other value: `"linfoot"`, the text of
1.0.0).

## Version impact (MAJOR / MINOR / PATCH and why)

SPEC-04 MINOR: a formula for a case that the spec did not treat on its own, and a setting.

## Evidence (test output, calibration numbers, references)

- `tests/unit/test_information.py::test_a_copy_of_a_yes_no_column_needs_the_share_of_entropy`:
  a yes/no column and its relabelled copy, 2,000 rows. Share of entropy: strength 1.0, one group.
  Linfoot: strength 0.866, no group.
- The change can also remove a group. Titanic, `pclass` with `fare`: 0.867 nats. As a Linfoot
  coefficient that is 0.907, just above the threshold, and the two are grouped. As a share of
  the entropy of `pclass` it is 0.86, and they are not. Fare explains 86% of the uncertainty
  about class, which is a strong relation and no copy. `info.redundancy` scores 0.63 on Titanic
  as specified and 1.00 as proposed.
- Adult, `education` with `education-num`: strength 1.00 and one group either way.
- Theil (1970), the uncertainty coefficient, is this share for two discrete columns.
