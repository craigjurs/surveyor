# The check contract

Everything a custom check must define, and the rules it must keep. The package refuses to register
a check that breaks the first table, and says which attribute is wrong.

## Contents

- [Attributes](#attributes)
- [What `run` receives](#what-run-receives)
- [What `run` returns](#what-run-returns)
- [From a measure to a score](#from-a-measure-to-a-score)
- [Settings](#settings)
- [How the check counts in the report](#how-the-check-counts-in-the-report)
- [Rules](#rules)
- [Common mistakes](#common-mistakes)

## Attributes

| Attribute | Type | Meaning |
|---|---|---|
| `id` | text | `<family>.<name>`, lowercase, for example `quality.allowed_range`. The family is one of `quality`, `target`, `coverage`, `info`, `cluster`, `ts`, `text`. An ID that is already taken is refused. |
| `version` | text | `MAJOR.MINOR.PATCH`. Raise it whenever the same data could get another score. |
| `category` | text | Where the score is counted: `quality`, `target`, `coverage`, `information`, `temporal`, `text` or `other`. |
| `title` | text | A few words, shown as the heading of the result. |
| `applies_to` | frozenset of `TaskType` | The tasks the check runs for. `TaskType.ANY` means every task. The others: `CLASSIFICATION`, `REGRESSION`, `CLUSTERING`, `REPRESENTATION`, `FORECASTING`. |
| `requires` | frozenset of text | What the data must have, or the check is skipped: `target`, `time`, `text`, `numeric>=N`, `categorical>=N`, `rows>=N`. |
| `explanation` | `Explanation` | Four sentences: `what`, `why`, `bad_means`, `analogy`. None may be empty. |
| `blocking` | bool | `True` only if a FAIL of this check must give the verdict NO-GO. Default `False`. |
| `config_defaults` | mapping | The keys a person may set for this check, with their defaults. |
| `investigate` | tuple of text | Optional. Names of playbooks for a follow-up. Leave it empty for a custom check. |

Imports:

```python
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp, log_ramp, worst
from surveyor.core.schema import ColumnType
from surveyor.core.task import TaskType
```

## What `run` receives

`run(self, ctx)` gets one `SurveyContext`:

| Field | What it holds |
|---|---|
| `ctx.data` | The table as a pandas DataFrame. Read it. Copy before you change anything. |
| `ctx.schema` | For each column: `inferred` (a `ColumnType`), `n_missing`, `missing_rate`, `n_unique`, `unique_ratio`. |
| `ctx.task` | The task: `type`, `target`, `time`, `groups` and the other fields the person gave. |
| `ctx.config` | The configuration. Use `self.params(ctx)` for this check's own settings. |
| `ctx.rng_for(self.id)` | This check's random generator, always from the same start. |
| `ctx.sample(max_rows, key)` | All rows, or a random sample when there are more than `max_rows`. |
| `ctx.reference` | The second table, when the person gave one. Otherwise `None`. |

Column types to choose columns by: `NUMERIC_CONTINUOUS`, `NUMERIC_DISCRETE`, `BOOLEAN`,
`CATEGORICAL`, `DATETIME`, `TEXT`, `IDENTIFIER`, `CONSTANT`, `EMPTY`.

## What `run` returns

Exactly one result, built by one of three helpers:

| Helper | Use it when |
|---|---|
| `self.result(score=, summary=, evidence=, recommendations=, confidence=)` | the check judged the data |
| `self.skip("reason")` | the rule cannot be judged on this data |
| `self.info(summary=, evidence=)` | the check only describes and gives no score |

- `score` is from 0.0 (worst) to 1.0 (best).
- `summary` is one sentence with the main count.
- `evidence` is a dictionary of plain values: numbers, text, lists and dictionaries of those.
- `recommendations` is a list of next steps, empty when nothing is wrong.
- `confidence` is from 0.0 to 1.0, and 1.0 unless the check has a reason to be less sure, for
  example because it sampled or had few rows.

If `run` raises an error, the survey goes on and the result of this check is marked as an error.

## From a measure to a score

`ramp(x, good=, bad=)` is 1.0 at `good`, 0.0 at `bad` and linear between. It works in both
directions: `ramp(share_bad, good=0.0, bad=0.05)` falls as the share grows, and
`ramp(share_ok, good=0.99, bad=0.90)` rises with it. `log_ramp` does the same on a logarithmic
scale, for measures that span several powers of ten. `worst(a, b)` takes the lower of several
part scores.

| Score | Severity |
|---|---|
| 0.80 and above | pass |
| 0.50 to below 0.80 | warn |
| below 0.50 | fail |

So with `good=0.0` and `bad=0.05`, a share of 1% scores 0.80 (the edge of pass), 2.5% scores 0.50
(the edge of fail) and 5% or more scores 0.0. Work these three points out for the person's anchors
and ask whether they match what the team means by fine, worrying and unusable.

## Settings

`config_defaults` lists every key the check reads. A person sets them in the configuration:

```toml
[checks."quality.allowed_range"]
limits = { age = [0, 120] }
bad_share = 0.02
```

A key that is not in `config_defaults` is refused with a message that names the allowed keys.

## How the check counts in the report

- Inside its category the check counts with weight 1.0, the same as a built-in check, unless a
  rubric file gives it another weight.
- A category counts only for the tasks whose rubric gives it a weight. `temporal` counts for
  forecasting, and `other` for no task: a check there appears in the report and does not move
  the overall score.
- A skipped check and a check without a score do not count.
- A blocking check that fails caps the overall score at 0.49 and gives the verdict NO-GO.

## Rules

1. **Never change `ctx.data`.** Other checks read the same table after yours.
2. **Aggregates only in `summary` and `evidence`.** Counts, shares, column names, and numeric
   limits the team set itself. No row. No cell value of a text or identifier column. A category
   label only when at least 5 rows have it.
3. **Deterministic.** No clock, no network, no global random state.
4. **One result, always.** Skip with a reason when the data does not fit.
5. **Fast enough.** A check on a million rows should sample with `ctx.sample`, and then put
   `sampled`, `sample_rows` and `total_rows` in the evidence.
6. **No new requirement on the person's machine** beyond what the plugin package declares.

## Common mistakes

| Mistake | What happens | Do this |
|---|---|---|
| A perfect score when the column is absent | the report says the rule holds, and nobody looked | `self.skip(...)` |
| Ladder steps beyond the `bad` anchor | every step scores 0.0 and the ladder test fails | keep the steps between the anchors |
| Values in the summary ("customer 4411 has...") | private data in a shared report | counts and column names |
| `numpy.random.rand()` | another score on every run | `ctx.rng_for(self.id)` |
| The same defect as a built-in check | it is counted twice | change the settings of the built-in check |
| `blocking = True` for a rule that only matters a little | every small breach stops the project | leave it `False` |
| Forgetting to raise `version` after a change | scores move and nobody can tell why | raise it |
