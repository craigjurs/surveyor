---
name: surveyor-check-author
description: Write a custom Surveyor check for a team's own data rules, as a small plugin package that registers through the surveyor.checks entry point, with planted-flaw tests from surveyor.testing. Use when someone wants to add their own readiness check, business rule, limit or threshold to Surveyor, wants a Surveyor report to fail or warn on a condition the built-in checks do not cover, or asks how to extend Surveyor, write a plugin for it or test a check they wrote. Do not use it to run a survey or to explain a report.
---

# Write your own Surveyor check

Skill version 0.5.0. Requires data-surveyor ==0.5.0.

The package measures what every dataset shares: gaps, duplicates, leakage, coverage. A team also
has rules of its own: "an age is never negative", "every order has a known store". A **custom
check** puts such a rule on the same scale as the built-in ones, so it appears in the same report
with a score, a severity and plain words.

Think of the package as a workshop with calibrated gauges on the wall. You are adding one more
gauge. It has to read the same way as the others, or nobody can trust the wall.

If your environment has notes in `references/hosts/`, read the one that matches.

## Ground rules

1. **A check measures and never changes.** `run` reads `ctx.data` and returns one result. It does
   not drop, fill or fix anything.
2. **Aggregates only.** The summary and the evidence hold counts, shares and column names. No row,
   and no cell value of a text or identifier column, because a report is passed around.
3. **Same data, same score.** No clock, no network, no unseeded randomness. If the check samples,
   it takes its generator from `ctx.rng_for(self.id)`.
4. **A check is proven by its tests.** A check without the three tests in step 5 is a guess. Do not
   hand one over.
5. **Never move a limit to make a test pass.** If the planted flaw is not found, the check or the
   planted flaw is wrong. Find out which.

## 1. Check the environment

```
Shell:   python scripts/check_env.py
Python:  from check_env import check_env; check_env()
```

If `ok` is false, give the person the text in `action` and stop.

## 2. Pin the rule down

Ask, at most once and only for what is missing:

- **The rule in one sentence.** "A unit price lies between 0 and 10,000."
- **What breaks it, with a number.** At what share of bad rows is the data unusable? That share
  becomes the `bad` anchor of the score. If the person has no number, propose one and say it is a
  proposal.
- **Stop or warn?** Should the worst case stop the project (a blocking check, verdict NO-GO), or
  lower the score like any other finding? Blocking is rare: keep it for data that must not be
  trained on at all.
- **Which tasks?** Every task, or only some (classification, regression, forecasting, clustering).

First look at whether a built-in check already covers the rule:

```
Shell:   surveyor checks list --json
Python:  surveyor.list_checks().model_dump(mode="json")
```

If one does, say so and show its settings. A second gauge for the same thing counts the same
defect twice.

## 3. Start from the template

Copy `references/template/` to a new folder outside the package, and rename `team-checks` and
`team_checks` to the person's own name. It is a complete, tested plugin:

| File | What it is |
|---|---|
| `pyproject.toml` | the package, with the entry point that lets Surveyor find the checks |
| `src/team_checks/__init__.py` | imports each check module, which registers the checks |
| `src/team_checks/allowed_range.py` | one check: numbers outside the limits a team has set |
| `tests/test_allowed_range.py` | the three tests, plus one for privacy and one for repeatability |

## 4. Write the check

Read `references/contract.md` for every attribute and rule. The shape is always the same:

```python
@register_check
class AllowedRange(Check):
    id = "quality.allowed_range"          # <family>.<name>
    version = "1.0.0"
    category = "quality"
    title = "Values inside the allowed limits"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    explanation = Explanation(what="...", why="...", bad_means="...", analogy="...")
    config_defaults = {"limits": {}, "bad_share": 0.05}

    def run(self, ctx: SurveyContext) -> CheckResult:
        ...
        return self.result(score=..., summary="...", evidence={...}, recommendations=[...])
```

Four decisions carry the check:

- **The measure.** One number that says how much of the data breaks the rule: usually a share of
  rows or of columns.
- **The two anchors.** `ramp(measure, good=..., bad=...)` gives 1.0 at `good`, 0.0 at `bad` and a
  straight line between. From 0.80 up the result passes, from 0.50 it warns, below it fails. Put
  the anchors in `config_defaults` so the team can change them without changing code.
- **When to skip.** If the rule cannot be judged on this data (the column is absent, there are too
  few rows), return `self.skip("...")` with the reason. A skipped check does not count. Never
  return a perfect score for data the check could not judge.
- **The words.** `summary` says what was found, with the count. `explanation` has four parts,
  each a full sentence a newcomer can read: what it measures, why it matters, what a low score
  means, and one analogy.

## 5. Prove it with the three tests

`surveyor.testing` has made-up data with planted flaws, and three assertions. Each one answers a
question a reviewer will ask.

| Test | Question | Assertion |
|---|---|---|
| Detection | Does it find a flaw I planted? | `assert_detects(check_id, clean, flawed)` |
| No false alarm | Does it stay quiet on clean data? | `assert_no_false_alarm(check_id, clean)` |
| Ladder | Does the score fall steadily as the flaw grows? | `assert_monotone(check_id, [step0, step1, ...])` |

The ladder needs at least three steps, and five is better. Choose steps that lie between the two
anchors: steps beyond the `bad` anchor all score 0.0, and then the score cannot fall.

Run them:

```
Shell:   python -m pytest
Python:  import pytest; pytest.main(["tests"])
```

Add two more tests, as the template does: the evidence holds counts and names only, and two runs
on the same data give the same score.

## 6. Install it and see it in a report

A check that Surveyor cannot find does nothing. Install the plugin into the environment that runs
Surveyor, then confirm that the check is listed:

```
Shell:   pip install -e .
         surveyor checks list
         surveyor explain quality.allowed_range
Python:  import team_checks
         surveyor.explain("quality.allowed_range").model_dump(mode="json")
```

Where a package cannot be installed, for example in a notebook, importing the module (or running
the cell that defines the class) registers the check for that session.

Then scan a real file with the check's settings in the configuration, and read the result:

```
Shell:   surveyor scan data.csv --task classification --target churned --config surveyor.toml
Python:  surveyor.survey("data.csv", task="classification", target="churned",
                         config={"checks": {"quality.allowed_range": {"limits": {"age": [0, 120]}}}})
```

In `surveyor.toml` the same settings read:

```toml
[checks."quality.allowed_range"]
limits = { age = [0, 120] }
```

Every number you quote from that report follows the number rule: take it from the report or the
digest, and do not recompute it.

## 7. Tell the person what the check changes

A custom check joins the score. State this in plain words when you hand over:

- **Weight.** It counts with weight 1.0 inside its category, like a built-in check. With eight
  other quality checks it is one ninth of the quality score. A team that wants it to count more or
  less sets the weight in its own rubric file.
- **Comparing reports.** A report with the check's score and one without it are not on the same
  scale. A report made before the plugin was installed does not hold the check at all, and
  `surveyor diff` then lists it under the checks that were added. Once the plugin is installed,
  the check is in every report, and it is skipped where it has no settings.
- **Version.** Raise the check's `version` whenever the same data could get another score: new
  anchors, a new measure, a fixed bug. A reader then knows why a score moved.
- **What it is not.** It is the team's own rule. It is not calibrated against the reference
  datasets of the package, and its anchors are the team's judgement. Say so.

## When to stop and ask

- The rule needs data the survey does not have (a second table, a live system). A check sees the
  one table it is given, and an optional reference table.
- The rule is a cleaning step ("remove the test accounts"). That is preparation, not a check.
- The person wants to change a built-in check's result. That is a setting or a proposal to the
  package, not a plugin.
