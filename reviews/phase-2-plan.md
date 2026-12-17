# Phase 2 plan: tasks and scoring

Spec: `specs/02-tasks-and-scoring.md` 1.1.0, with the proposals accepted after the Phase 1 review.

## Order of work

1. Accepted proposals in code: missing-value markers (0007), exported row numbers (0010), the cap on
   GO (0012). Proposal 0008 belongs to milestone S1.
2. `core/task.py`: the full `TaskSpec`. `tasks.py`: checks the task against the data.
3. `scoring/rubrics.toml` and its loader. `core/scoring.py` keeps the arithmetic.
4. `ctx.sample(stratify=...)`, `models/prep.py` (features as a matrix) and `models/cv.py` (folds,
   out-of-fold predictions, metrics).
5. Eight checks in `checks/target/`.
6. Generators: `with_leakage`, `with_imbalance`, `with_label_noise`, `with_random_labels`.
7. Report schema 1.2, HTML, command-line flags.
8. Tests, calibration entries, concept docs, check pages.
9. Release workflow. It is written, not run: nothing is published without the owner's go-ahead.

## Spec questions

- 4.1 rejects a target with fewer than 2 classes as an input error, while `target.validity` also
  fails on it. The input error comes first, so the rule in the check only matters for a check that
  is run on its own.
- Numbers stored as text in a regression target are "converted with a warning". The data itself is
  left alone, so the quality checks still see what is in the file.
