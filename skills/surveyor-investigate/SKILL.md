---
name: surveyor-investigate
description: Investigate a problem that a Surveyor report flagged, such as target leakage, missing data patterns, duplicates, outliers, class imbalance, label noise, weak signal, too few rows or badly typed columns, using the playbook for that check. Use when someone asks to dig into, diagnose, find the cause of, or find options to fix a specific Surveyor finding, or says yes to investigating the top issue of a report.
---

# Investigate a Surveyor finding

Skill version 0.5.0. Requires data-surveyor ==0.5.0.

A report says *that* something is wrong and how much it costs. An investigation finds out *why*,
and what the person can do about it. Each check has a playbook for this. Follow the playbook and
do not improvise: it lists the questions worth answering and tells you when to stop.

If your environment has notes in `references/hosts/`, read the one that matches.

## Ground rules

1. **Your numbers are exploratory.** Anything you compute during an investigation is your own
   analysis. Label it "exploratory" wherever it appears, in tables, charts and sentences. Never
   present it as a Surveyor result, and never use it to correct a Surveyor score. Scores change in
   one way only: the data changes and the package scans it again.
2. **Work on copies.** Write code and outputs to `surveyor-work/investigations/<slug>/`
   (under `SURVEYOR_WORK_DIR` if it is set). Read the person's data. Do not write to it.
3. **Keep the data private.** Report counts, rates and column names. Do not put rows or cell values
   in your answer. When an example would help, describe it ("rows where the cancellation date is
   filled in") and do not quote it.
4. **Propose, do not apply.** Lay out the fix options with their trade-offs. Change the data only
   when the person asks, and then on a copy.

## 1. Pick the playbook

Each check names its playbooks. Take them from the "Playbooks" line of the digest, or ask the
package:

```
Shell:   surveyor explain target.leakage --json
Python:  surveyor.explain("target.leakage").model_dump(mode="json")
```

The `investigate` field holds the slugs. The playbook is `references/playbooks/<slug>.md`.

| Slug | For the checks |
|---|---|
| `missing-patterns` | `quality.missing` |
| `duplicate-groups` | `quality.duplicates` |
| `outlier-review` | `quality.outliers` |
| `type-cleanup` | `quality.types`, `quality.cardinality`, `quality.constant`, `quality.balance` |
| `size-options` | `quality.size` |
| `leakage-forensics` | `target.leakage` |
| `imbalance-options` | `target.balance` |
| `label-noise-review` | `target.label_consistency` |
| `signal-diagnosis` | `target.signal`, `target.validity`, `target.distribution` |
| `more-data-estimate` | `target.learning_curve`, `target.sample_sufficiency` |
| `hole-characterisation` | `coverage.holes`, `coverage.pairwise`, `coverage.stratified` |
| `density-review` | `coverage.density`, `coverage.discrepancy` |
| `category-gaps` | `coverage.categorical` |
| `deployment-shift` | `coverage.reference` |
| `redundancy-pruning` | `info.spectrum`, `info.redundancy` |
| `relevance-deep-dive` | `info.relevance`, `info.target_information` |
| `collinearity-fixes` | `info.conditioning` |
| `structure-check` | `info.noise_floor` |
| `cluster-validity` | `cluster.tendency`, `cluster.structure`, `cluster.stability` |
| `time-index-repair` | `ts.index_integrity`, `ts.gaps` |
| `forecast-readiness` | `ts.history`, `ts.forecastability`, `ts.seasonality_trend`, `ts.baseline_backtest` |
| `intermittent-demand-options` | `ts.intermittency` |
| `break-review` | `ts.structural_breaks` |
| `series-outlier-review` | `ts.outliers` |
| `time-leakage-forensics` | `ts.exogenous_leakage` |
| `text-validity` | `text.validity` |
| `text-length` | `text.length` |
| `text-duplicates` | `text.duplicates` |
| `text-pii` | `text.pii` |
| `text-topics` | `coverage.text_diversity` |
| `text-queries` | `coverage.text_queries` |
| `text-format` | `text.finetune_format` |
| `text-rag-corpus` | `text.rag_corpus` |
| `text-contamination` | `text.contamination` |

If the person did not name a finding, take the first entry of the digest's priority list:

```
Shell:   python scripts/digest.py REPORT.json
Python:  surveyor.digest("REPORT.json").to_markdown()
```

Read the check's `summary`, `evidence` and `recommendations` in the report JSON before you start.
They tell you which columns are involved, so you do not search the whole table.

## 2. Follow the playbook

Every playbook has the same six parts:

1. **When to use**: the results that lead here.
2. **Questions to answer**: what the investigation should find out.
3. **Steps**: analysis steps with short code sketches. Adapt the column names. Save the code you
   run in the investigation folder so the person can rerun it. Save the code itself, also when
   you ran it in a notebook cell. A file that only points at a cell or a chat is not saved code.
4. **What to report**: the tables or charts to produce.
5. **Fix options**: each with its trade-offs and when it is the wrong choice.
6. **Stop when**: the limits. Respect them. An investigation that sprawls costs more than it finds.

Use the same data the scan used: the prepared file in the working folder if there is one,
otherwise the original. If the scan sampled a large table, your counts on the full table can
differ from the report's. Say so if it comes up.

## 3. Report the findings

Write a short report:

- **What the report said**: the check ID, its score and its summary, quoted from the digest.
- **What you found (exploratory)**: the answers to the playbook's questions, with the tables it
  asks for. Put the word "exploratory" in the heading of this part and in each table caption.
- **Options**: the playbook's fix options that fit what you found, each with its trade-off. Say
  which one you would choose and why. Say too when the right move is to change nothing.

Check the answer before you send it, every time:

```
Shell:   python scripts/verify_numbers.py REPORT.json surveyor-work/investigations/SLUG/findings.md
Python:  from verify_numbers import verify; verify("REPORT.json", open("surveyor-work/investigations/SLUG/findings.md").read())
```

It compares each number on a line that names a check with the report, and it skips lines and
sections marked "exploratory". So a number of your own that it flags is one you forgot to label.
This happens most in the options and the closing lines, where a count from your analysis is
repeated ("leaves 1,600 rows"). Say "exploratory" there too, then run the check again until it
finds nothing.

## 4. After a fix: scan again and compare

If the person applies a fix, or asks you to apply one to a copy, measure the effect with the
package. Write the new report to its own folder so the old one stays:

```
Shell:   surveyor scan FIXED_DATA --task classification --target TARGET --json --out surveyor-work/after --format json,html
Python:  after = surveyor.survey(FIXED_DATA, task="classification", target="TARGET")
         after.to_json("surveyor-work/after/surveyor-report.json")
```

Use the same task, target and groups as the first scan. Then compare:

```
Shell:   surveyor diff surveyor-work/surveyor-report.json surveyor-work/after/surveyor-report.json
Python:  surveyor.diff("surveyor-work/surveyor-report.json", "surveyor-work/after/surveyor-report.json").to_text()
```

The comparison shows the change in the overall score, the verdict, each category and each check.
It also says whether the data changed (`same_data`) and whether the tool or its settings changed
(`same_tool`). If `same_tool` is false, part of the change can come from the tool, so say that.

When your answer names the rescan or the comparison as a next step, write it in the form you used
yourself in this session. If you ran Surveyor through Python, as in a notebook, write the Python
line and leave the shell line out. A command the person can't run is no help to them.

A fix often moves more than one check. Removing rows with missing values, for example, raises
`quality.missing` and can lower `quality.size`. Report both.
