---
name: surveyor-interpret
description: Explain a Surveyor data readiness report and the methods behind it in plain language. Use when someone has a surveyor-report.json or HTML report, asks what a score, check, grade or verdict means, asks why a score is low, what to fix first, or whether the data is ready, or asks how a method such as leakage detection, cross-validation, ROC AUC, learning curves or events per variable works. Use it right after a Surveyor scan to explain the result.
---

# Explain a Surveyor report

Skill version 0.4.0. Requires data-surveyor ==0.4.0.

The report holds measurements. Your job is to say what they mean for this person's project, in
words they can act on, without changing a single number.

If your environment has notes in `references/hosts/`, read the one that matches.

## Ground rules

1. **The number rule.** Every Surveyor score, grade, verdict, confidence and check metric that you
   state comes from the report, in the form the digest shows it. Do not estimate, recompute or
   adjust one, and do not round it differently. If a number you want is not in the report, say that
   the report does not have it.
2. **Keep the data private.** Do not quote rows or cell values. Column names are fine.
3. **Say where a statement comes from.** What the report measured is a Surveyor result. What you
   know from general experience is your own judgement. Keep the two apart in your wording.

## 1. Read the digest

```
Shell:   python scripts/digest.py REPORT.json
Python:  surveyor.digest("REPORT.json").to_markdown()
```

`surveyor digest REPORT.json` prints the same text. The digest has the verdict, grade, overall
score and confidence, the blocking failures, a table of categories, and the **priority list**: the
checks that did not pass, in a fixed order (blocking failures first, then by how much each one
pulls the overall score down). Because the package computes the order, the top issues are the same
every time.

Read the digest, not the raw report. Open the report JSON only when you need one detail that the
digest leaves out, such as the full evidence of a check. Add `--top 0` (`top=None`) to see every
check that did not pass.

If the digest's "Data" line says the rows are a sample, say so in your first lines: how many rows
were surveyed out of how many. Counts that the report marks as estimates (`"estimated": true`, or
"about" in a summary) are scaled up from the sample, so call them estimates.
`references/concepts/sampling-large-tables.md` explains the method.

If the person has only the HTML file, ask for the JSON file that was written next to it, or run the
scan again with the `surveyor-survey` skill.

## 2. Answer in this shape

For a whole report, write the answer in this order. Keep it short: most people read the first lines
and one issue.

1. **One line** with the verdict, the grade, the overall score and the confidence.
2. **Blocking failures**, if there are any, before everything else. A blocking failure caps the
   verdict whatever the other scores are, so the person needs to hear it first.
3. **The top three issues** from the priority list, in the digest's order. For each one:
   - what the check found, with its ID in backticks and its score,
   - what that means, with **one** analogy (the concept doc has one),
   - why it matters for *this* task,
   - the next step (the digest's "Next step" line is the package's own recommendation).
4. **One line on balance**, when the digest has a "Balance of the columns" section: name the
   lopsided columns it lists, with their percentages. This is information and no finding, so
   don't call it a problem. Say why it could matter for this task in a few words, for example
   that a model sees few rows of the smaller groups.
5. **One line on what looks good**, from the digest's "What looks good" section.
6. **For a forecasting task, three lines on how to go on**, taken from
   `references/concepts/forecasting-good-practice.md`: the simple forecast to beat
   (`best_baseline` and `best_mase` of `ts.baseline_backtest`), the kinds of model that fit
   what the report shows, and the reminder to test on later periods, never on a random split.
   The person is about to build a model, and these are the mistakes that cost most.

What the words mean, when the person asks:

| Word | Meaning |
|---|---|
| Verdict | GO: no reason found to hold back. CAUTION: usable, with named problems to look at first. NO-GO: a blocking failure, or too many problems. INCOMPLETE: too many checks could not run. |
| Grade | The overall score as a letter, A to F. |
| Overall score | 0 to 1. The weighted mean of the category scores for this task. |
| Confidence | 0 to 1. How much of the planned measurement was possible. Low confidence means "we could not look closely", not "the data is bad". |
| Held back from GO | A check scored so low that the verdict stays at CAUTION although the overall score is high. |

Five habits make the answer useful:

- **Explain a term the first time you use it.** Many readers have no statistics background. The
  first time a technical word appears, add what it means in a few words, in the same sentence:
  "leakage (a column that gives the answer away)", "AUC 0.96, where 0.50 is guessing and 1.00 is
  perfect", "the learning curve (how the result changes as rows are added)", "cardinality (how
  many different values a column has)". Once is enough. The concept docs have the plain wording.
  A check ID such as `target.signal` is a name, not an explanation, so say what the check looks at.
- **Use the balance of a column when you explain a finding about it.** The report's
  `quality.balance` evidence lists the share of every value of each column with few values. "Half
  the rows with a missing `income` are in one `region`, which holds 8% of the rows" tells more
  than either number alone.
- **Relate each issue to the task.** "30% of `income` is missing" matters more when income is a key
  feature than when it is one of two hundred columns.
- **Stay with the evidence.** A leakage suspect is a question ("when is this column filled in?"),
  not proof. Say it that way.
- **Do not soften a NO-GO or inflate a GO.** The verdict is the package's, and the person will act
  on it.

When a category shows `n/a`, no check of that category ran in this version. Say that it was not
measured. Do not treat it as a pass or a fail.

## 3. Method questions

When the person asks how something works ("what is AUC?", "why does leakage matter?"), answer from
the concept doc: `references/concepts/<slug>.md`. The digest names the right slugs on each check's
"Concepts" line, and `references/concepts/reading-a-report.md` and `scoring.md` cover the report
and the scores themselves.

For a single word the person does not know ("what is a fold?", "what does collinear mean?"), use
`references/concepts/glossary.md`. It has each term in one or two plain sentences, a pointer to
the longer concept doc, and a free outside source to pass on when the person wants to read more.
When your answer has to use a statistical term, say in a few words what it means the first time.

Each concept doc has the same parts: one sentence, an analogy, how Surveyor uses the method, how to
read the number, and pitfalls. Use its analogy and mention the pitfall that applies. Give the short
version first and offer more.

`references/checks/<check ID>.md` is the reference page of one check: what it measures, its
settings and how the score is computed.

If no concept doc covers the question, say so, then answer from general knowledge and mark the
answer as such: "This is general background, not from Surveyor's documentation."

To see what one check does without a report:

```
Shell:   surveyor explain target.leakage --json
Python:  surveyor.explain("target.leakage").model_dump(mode="json")
```

## 4. Check the numbers before you send

Write your draft to `surveyor-work/answer.md` (or `SURVEYOR_WORK_DIR`), then run:

```
Shell:   python scripts/verify_numbers.py REPORT.json surveyor-work/answer.md
Python:  from verify_numbers import verify; verify("REPORT.json", open("surveyor-work/answer.md").read())
```

It compares every number near a check ID, a category name or the words score, grade, verdict and
confidence with the report. Where the `surveyor` command is not installed, it also reports each
line that tells the person to run that command: rewrite such a line in the Python form. For each mismatch it prints the line and the correct value. Fix the
draft and run it again until it reports none (the Python form returns an empty list). Then send
the text of the draft as your answer.

This step exists because a retyped number is the easiest mistake to make and the hardest for the
person to notice.

## 5. Offer the next step

End by offering to investigate the top issue with the `surveyor-investigate` skill. Name the issue
and its check ID, so the person can say yes in one word.

If the person changes the data and scans again, compare the two reports. Do not compare the scores
by hand:

```
Shell:   surveyor diff OLD.json NEW.json
Python:  surveyor.diff("OLD.json", "NEW.json").to_text()
```

When your answer names this step, write it in the form you used yourself in this session. If you
ran Surveyor through Python, as in a notebook, write the Python line and leave the shell line out.
A command the person can't run is no help to them.
