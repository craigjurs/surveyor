# Calibration

## In one sentence

Calibration runs Surveyor on datasets we already understand and checks that good data scores above
bad data.

## Analogy

You test a kitchen scale with weights you know. If a 1 kg bag of sugar reads heavier than a 2 kg
bag of flour, the scale is useless, even if one of the two readings happens to be right.

## How Surveyor uses it

`python -m benchmarks.run --offline` surveys every dataset in `benchmarks/manifest.toml` and runs
three kinds of test:

- **Expectation**: a dataset gets an allowed verdict, or a score inside set limits.
- **Ordering**: one dataset scores above another, such as real labels above shuffled labels.
- **Monotonicity**: we plant a flaw and make it worse step by step. The score must fall as the flaw
  grows, measured by a Spearman correlation of −0.9 or lower.

Every dataset also gets an automatic test that no check ended in an error. In Phase 0 that is the
only test, on one dataset: iris.

## How to read the number

Open `calibration.md` in the newest folder under `benchmarks/results/`. Look at failed tests, then
at "Changes since last run". A score that moved when nobody meant to move it is the most useful
thing on the page.

Ordering and monotonicity matter more than exact scores. Whether clean wine data deserves 0.84 or
0.88 is a matter of taste. Whether it beats the same data with 40% of its cells missing isn't.

## Pitfalls

- Passing calibration shows that scores rank sensibly on these datasets. Yours may differ.
- Tuning anchors until every test passes would fit Surveyor to its own benchmark. For that reason
  an anchor changes only through a spec amendment, one at a time, with before and after numbers.
- Small datasets such as iris (150 rows) move a lot when a single check changes.

## Further reading

- `specs/CAL-calibration.md` has the manifest format and the entries each phase must add.
- [Scoring](scoring.md) explains the anchors that calibration tests.
