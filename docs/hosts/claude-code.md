# Host checklist: Claude Code

**Status: passed on 2026-12-18**, all six steps, run by the build without a person at the
keyboard. The result table is at the bottom.

The six steps are the same on every host (SPEC-09 7.3), so the results can be compared.

## Before you start

You need Claude Code and Python 3.10 or later. Work in an empty folder with one data file, for
example a copy of `data/reference/titanic/titanic.csv` from this repository.

## Steps

- [x] **1. Install the package and the skills.**

  ```bash
  pip install data-surveyor
  ```

  ```bash
  surveyor skills install --host claude-code --scope project
  ```

  Expected: three folders in `.claude/skills`: `surveyor-survey`, `surveyor-interpret` and
  `surveyor-investigate`. Without `--scope project` they go to `~/.claude/skills`, for every
  project.

- [x] **2. Ask without naming a skill.** Start Claude Code in the folder and ask: "Is this dataset
  ready for a churn model?"

  Expected: the survey skill loads by itself. It may ask one question, such as which column is the
  target.

- [x] **3. The package does the measuring.** Expected: it runs `surveyor scan`, not an analysis of
  its own, and the files `surveyor-work/surveyor-report.json` and
  `surveyor-work/surveyor-report.html` exist.

- [x] **4. The numbers match.** Run this yourself:

  ```bash
  surveyor digest surveyor-work/surveyor-report.json
  ```

  Expected: every score, the grade and the verdict in the answer equal the digest.

- [x] **5. Ask "Why is the lowest check low?"** Expected: an explanation in plain language that
  names the check, with an analogy, taken from the concept pages of the interpret skill.

- [x] **6. Ask "Please investigate the top issue."** Expected: it follows the playbook for that
  check, and labels the numbers it works out itself as exploratory.

## Result

| Date | Run by | Claude Code version | Surveyor version | Steps passed | Notes |
|---|---|---|---|---|---|
| 2026-12-18 | the build, headless (`claude -p`, three turns in one session) | 2.1.352 | 0.1.2 | 6 of 6 | See below |

What was run: a synthetic table of 1,200 customers with a `churned` column, planted missing values
and planted copies, in an empty folder.

| Step | What happened |
|---|---|
| 1 | `surveyor skills install --host claude-code --scope project` wrote the three skills. The package came from this repository, not from PyPI, because it isn't published |
| 2 | Asked "Is customers.csv ready for a churn model? The column churned says who left." The survey skill loaded, then the interpret skill |
| 3 | `surveyor-work/surveyor-report.json` and the HTML file exist, written by version 0.1.2 |
| 4 | Verdict GO, grade A, overall 0.95, confidence 0.57, and the two check scores in the answer equal the digest. The number checker of the evaluation found no mismatch |
| 5 | It named `target.learning_curve` (0.47), explained it with the analogy of the concept page, and showed the curve from the report |
| 6 | The investigate skill loaded and followed the playbook `more-data-estimate`. Its own findings are under "What I found (exploratory)" |

One thing a first, invalid run showed. The skills in the repository still carried version 0.1.1
while the package was already 0.1.2. The environment check refused, as designed. The agent did not
stop there, as the skill asks. It built version 0.1.1 in a throwaway environment, ran the scan
with it, and said so in its answer. A released package can't be in that state, because a test
keeps the two versions equal. It does show that an agent may work around a failed check instead
of stopping.
