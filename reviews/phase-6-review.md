# Phase 6 review: text for fine-tuning and retrieval

## Summary

Until now Surveyor read tables and series. Phase 6 teaches it to read **text**, for the two
ways a language model uses text.

- **Fine-tuning** (`--task finetune`). You have prompts with the responses you want, and a
  model will be trained on them. The model keeps what it reads.
- **Retrieval, also called RAG** (`--task rag`). You have documents, and a model will search
  in them to answer questions. The model stays as it is and looks things up.

```bash
surveyor scan answers.jsonl --task finetune
surveyor scan handbook/ --task rag --queries questions.txt
```

A table is bad when it can't predict the target. Text is bad in other ways: the model
**repeats** what is in it (a password, a broken template), it **can't find** what is not in
it, or the test that should catch this **was in the training text** all along. The nine new
checks follow those three worries.

| Check | The question in plain words |
|---|---|
| `text.validity` | Is the text readable at all? Empty records, the wrong encoding ("cafÃ©"), control codes, leftover HTML. |
| `text.length` | Is each record the right size and whole? Too short, too long for the model, cut off mid-sentence. For retrieval: how many pieces will the splitter make? |
| `text.duplicates` | How much is the same thing again, word for word or nearly? Does one prompt have answers that disagree? |
| `text.pii` | Does it hold email addresses, phone or card numbers, or working secrets such as keys and passwords? |
| `text.finetune_format` | Fine-tuning only: missing prompt or response, chats with roles out of order, unfilled template fields, refusals. |
| `text.rag_corpus` | Retrieval only: do the documents have a title, source and date, how old are they, how much is repeated header and footer, how many files could not be read? |
| `text.contamination` | Is the set you will test with already in the training text? |
| `coverage.text_diversity` | Over how many subjects do the records spread, and how evenly? |
| `coverage.text_queries` | Which of the questions you expect have nothing close in the corpus? |

Three rules hold for all of them:

1. **Everything runs on your machine.** No check sends text anywhere or downloads a model. A
   test blocks the network and runs every check.
2. **No text of a record appears in a report.** Counts, record numbers and masked examples
   only. A found key is shown masked, for example `A******************E`: the first and
   the last character, and stars for the rest.
3. **A secret in fine-tuning data makes the verdict NO-GO**, whatever the other scores are. A
   trained model can't forget.

Surveyor reads a folder of documents (text, Markdown, HTML, code, PDF, and **Word, PowerPoint
and Excel**, as you asked), a file with one record on each line, a table with a text column,
or a list of strings. Files it can't read are counted by reason (image, scanned PDF, old
Office format, password), so that a report on 2,500 files does not look like a report on
4,000.

The work is on the branch `phase-6-genai`. Package 0.5.0, report schema 1.6.

## What to check and why

You don't need to read the code. These are the things worth a look, most important first.

1. **The walkthrough on real documents** (section "Reference data walkthrough"). I surveyed
   81 files of this repository in five formats and the public set Dolly 15k. Do the results
   read like something you would trust? This is the best test of whether the phase does its
   job.
2. **Proposal 0051.** I measured each check on text where the right answer is known. Three
   rules of the spec gave wrong answers there, and I built corrected ones. One more finding
   needs your choice (near copies of short records). The proposal is summarised in plain
   words below. **Nothing in it is approved yet.**
3. **What the checks can't see** (section "Known limitations"). The detectors find patterns,
   not names. Query coverage with the built-in method matches words, not meaning. A reader of
   a report will assume more than that, so the reports and the pages say it each time. Is
   that honest enough for you?
4. **The skill evaluation ran.** Four of the five scenarios passed everything. The handbook
   scenario gave the right verdict each time; it needed a second run with a clearer follow-up
   line before the consistency gate was met. See "Skill evaluation". Two grader faults were
   fixed; one of the fixes is a judgement to check.
5. **The speed margin is thin.** 100,000 records took close to 9 minutes on this Mac, and
   the limit is 10.

## Proposal 0051 in plain words

The spec describes each method on paper. I built made-up corpora where I know the answer
(how many subjects, how many copies, which questions are covered), ran the methods, and
compared. Then I did the same on real text.

**1. The table checks misread text (built).** A text survey has no table, and the old checks
still ran on the list of records. They reported "99.5% duplicate rows" on a clean corpus. In
a text survey they are now skipped, with the reason shown.

**2. Counting subjects (built).** The spec groups the records into about 30 cells and
measures how evenly they fill. The grouping method always makes 30 cells of similar size, so
one subject and ten subjects both looked "perfectly diverse" (0.98 of 1). I now join cells
that are about the same thing. Result: 1 subject is found as 1 (score 0), 3 as 3, 10 as 10.

**3. Subjects, not grammar (built).** On Dolly the groups came out as "what is…", "list
of…", "give me…": the form of the question, not its subject. Common English words are now
left out before grouping. The groups are then sports, films and music, countries, energy.
Dolly's diversity score went from 0.56 to 1.00, which fits a set known for its breadth.

**4. "Is this question covered?" (built, with a limit).** The spec compares a short question
with how close long records are to each other. That is not a fair yardstick: 7 of 8 questions
on covered subjects were called uncovered. I now cut question-sized pieces out of the records
and use those as the yardstick. On the made-up corpus: 0 of 10 covered questions lost, 8 of 8
absent ones caught. On 48 real pages of this repository: 0 of 12 lost, 6 of 12 caught. So
the check rarely raises a false alarm, and it misses about half of the gaps on a small real
corpus. The report says so and names the remedy (a neural embedder, which needs a download
that you would have to allow).

**5. Small points (built).** Fourteen details the spec left open, each listed in the
proposal. Two worth knowing: Dolly is fetched as one file with a pinned fingerprint, not
through the `datasets` library, to avoid a large dependency. And a passage that sits next to
an instruction (the field `context`) is read as part of the prompt.

**6. Near copies of short records (not built, your choice).** The spec calls two records near
copies when 80% of their five-word runs agree. In a record of 30 words, changing two words
already breaks that. I planted 20% near copies in Dolly:

| Limit | Planted copies of 20 to 50 words that were found | Counted in clean Dolly |
|---|---|---|
| 0.8 (the spec) | 26% | 1.6% |
| 0.7 | 66% | 2.2% |
| 0.6 | 94% | 2.8% |

My recommendation is 0.6. It finds nearly all of them, and the price is that a few more
pairs which only share a passage are counted. The default stays 0.8 until you decide.

## Spec versions implemented

SPEC-06@1.1.0 with proposal 0050 (accepted) and with proposal 0051 points 1 to 6 switched on
and **not yet approved**. SPEC-00@3.4.0, SPEC-01@4.2.0, SPEC-02@2.4.0, SPEC-03@1.1.0,
SPEC-04@1.1.0, SPEC-05@1.2.0, SPEC-07@2.2.0, SPEC-09@3.2.0 and SPEC-CAL@1.1.0 as before.
Package 0.5.0, report schema 1.6, rubric 1.4.0.

## Requirements

| ID | Status | Tests |
|---|---|---|
| R-06.1 all processing local, no network call by any check | done | 2: a socket guard around a whole survey, and the token counter |
| R-06.2 loaders turn every input into text records | done, with proposal 0050 | 17 |
| R-06.3 embedder protocol, built-in `lsa` needs only scikit-learn | done | 4 |
| R-06.4 the nine checks | done, with proposal 0051 | 40 |
| R-06.5 no raw text in a report | done | 4, one of them over 5 seeds and both report formats |
| R-06.6 100,000 records in under 10 minutes | done, thin margin | 1 (slow) |

`scripts/trace.py` lists every requirement of SPEC-06 with at least one test.

## What was built

- `src/surveyor/text/`: `loaders.py` (folder, file of records, table, list), `office.py`
  (Word, PowerPoint, Excel, read with the standard library), `tokens.py`, `embed.py` (the
  built-in embedder and the optional neural one), `minhash.py` (near copies), `pii.py` (the
  detectors and the masking), and `read_corpus` for your own analysis.
- `src/surveyor/checks/text/`: the nine checks and what they share.
- The survey, the command line and the report know the two tasks. New options
  `--text-field`, `--prompt-field`, `--response-field`, `--queries`, `--topics`, `--eval`,
  each with the same argument in `surveyor.survey` and a test that both give the same report.
- `[genai]` in the configuration: the embedder, token limits, chunk size, the near-copy
  limit, the age after which a document counts as old, and limits for Office files.
- `surveyor.testing.synth`: `make_corpus`, `with_near_dups`, `with_pii`, `with_boilerplate`,
  `with_copies_and_secrets`.
- Ten concept pages: `embeddings`, `lsa`, `minhash-lsh`, `pii-detection`, `topic-entropy`,
  `query-coverage`, `rag-chunking`, `contamination` (the eight of the spec), and
  `text-encoding` and `finetune-format`. 21 new glossary entries under "Is the text fit for a
  language model?".
- Nine playbooks for the investigate skill, one for each check. The survey skill maps
  "fine-tune" and "chatbot over our documents" to the two tasks and has two preparation
  recipes.
- Twelve benchmark entries and five skill evaluation scenarios.

### Office files (proposal 0050)

Word, PowerPoint and Excel files in the current formats are read without a new dependency:
each is a zip archive of XML, and Python's standard library reads both. Only text is read. No
macro or formula is run, no link is followed, and no embedded object is opened. Guards: a
file that unpacks to more than 200 MB is not read, a workbook is cut after 200,000 cells, and
an XML part that names outside files is refused. The old binary formats (`.doc`, `.xls`,
`.ppt`) and files with a password are counted and not read, and the advice says to save them
in the current format.

## The custom skill

`.claude/skills/genai-dataset-evaluation/` holds the skill the build instructions ask for. It
is the reasoning behind SPEC-06 for whoever works on these checks next: the two readers of
text, six questions in the order to ask them, how each maps to a check, the rules for working
on the checks (local only, no raw text out, measure on a known answer first, never move a
threshold to pass a test), and how a finding counts as evidence under the NIST AI RMF, the
OWASP list for language models, ISO/IEC 42001 and the EU AI Act. Two reference files give
the measures and anchors of every check, and the ten things that went wrong during this
phase. Three test prompts are included and have not been run.

`.gitignore` kept the whole `.claude/` folder out of the repository. It now lets this one
skill in and nothing else.

## Test results

On this Mac (8 cores), Python 3.12:

- Full run of `pytest -m "not slow"`: **1,047 passed, none failed**, in about half an hour.
- The slow speed test (R-06.6) passed on its own: 100,000 records of about 300 tokens, in
  under 9 minutes for the survey.
- New tests: 47 in `tests/unit/test_text.py` (loaders, Office files, tokens, embedder,
  MinHash, detectors), 43 in `tests/unit/test_text_checks.py` (a whole survey, each of the
  nine checks, no raw text, no network, command line and Python give the same report), and
  the scenario checks in `tests/skills/test_evals.py`.
- ruff, mypy (strict, 136 source files), `scripts/trace.py` and `scripts/sync_skills.py
  --check`: clean.

**One unstable test, found and fixed after the full run.** The test that plants nine kinds
of personal data and looks for them in the report failed about one time in four. The report
did not leak. The test looked for the middle five digits of a planted number in a report
with all punctuation removed, and five digits in a row turn up by chance among the timings.
It now looks for the whole number when the value is short. Three runs of all five seeds pass. I
did not repeat the full run after this change to one test. CI does that.

## Calibration

`python -m benchmarks.run --update-summary`, with the network entries: **151 expectations,
all pass.** The summary for 0.5.0 is committed.

| Entry | What it is | Expected | Found |
|---|---|---|---|
| `pairs_10_topics` | 2,000 made-up pairs on 10 subjects | GO, 10 topics | GO, 10 topics, diversity 1.00 |
| `pairs_1_topic` | the same on one subject | 1 topic, diversity at most 0.1 | CAUTION, 1 topic, 0.00 |
| `documents_6_topics` | 1,000 made-up documents | GO, 6 topics | GO, 6 topics |
| `pairs+near_dups` | 20% near copies planted | 15% to 25% counted | 18.8% |
| `pairs+secrets` | 20 keys planted | NO-GO, 20 found | NO-GO, 20 found |
| `pairs+personal_data` | email and phone in 3% of the records | share 0.03, no block | 0.03, GO |
| `documents+boilerplate` | three footer lines in most pages | 3 lines found | 3 lines found |
| `dolly` | Dolly 15k as published | GO or CAUTION | GO, grade A, 0.96 |
| `dolly+copies_and_secrets` | Dolly with 20% near copies and 150 secrets | NO-GO | NO-GO, 0.49 |

Two ladders run with it: more planted copies never raise the duplicates score, and the clean
corpus always beats the one with copies.

One thing the calibration caught: with 20 keys planted, the first run found 18. A shortcut
skipped texts without a digit, and two keys of capitals only sat in such texts. Fixed, with a
test.

## Reference data walkthrough

### A folder of real documents in five formats

I copied 48 concept pages and 30 check pages of this repository into a folder and converted
a quarter of the concept pages to Word and a quarter to PDF. I added one old `.doc` file, one
Excel sheet (200 rows of the Titanic table) and one image. Then:

```bash
surveyor scan docs --task rag --queries questions.txt
```

`questions.txt` holds 12 questions on subjects the pages cover and 6 on subjects they don't
(sourdough bread, a visa for Japan, back pain, a bicycle tyre, the 1998 world cup, tomato
soup).

**Result: GO, grade B, 0.90.**

| Check | Result | Answer key: what is true |
|---|---|---|
| Files | 81 found, 79 read. Not read: 1 image, 1 old Office file | Right. The `.doc` and the `.png` are the two. Word, PDF and Excel were all read. |
| `text.validity` | no record empty or broken | Right: the conversions kept the text whole. |
| `text.length` | middle record 514 tokens, about 161 pieces of 512 tokens | Plausible for pages of one to four screens. |
| `text.duplicates` | none | Right: each page was copied once, in one format. |
| `text.pii` | none | Right: the pages hold no addresses or keys. |
| `coverage.text_diversity` | 6 topics, evenness 0.99 | The six are the six parts of Surveyor. See below. |
| `coverage.text_queries` | 3 of 18 uncovered | All 12 covered questions were kept. 3 of the 6 absent ones were caught (visa, back pain, world cup). 3 were missed. |
| `text.rag_corpus` | warn, 0.74: no document has title, source and date, and 2 files were not read | Right: plain files carry no date. Three repeated lines found, all real section headings. |

The six topics, by their most typical words:

1. target, AUC, model, leakage, signal
2. directions, variance, columns, features
3. series, season, forecasting, trend, horizon
4. coverage, holes, Sobol sequences
5. groups, gap statistic, cluster, structure
6. quality, cardinality, category

That is the list of Surveyor's own phases, found from the text alone. Nobody told the check
what the pages are about.

The three missed questions show the limit of matching words. "How to change a flat bicycle
tyre" shares "change" with pages on changes of level, and "recipe for tomato soup with
basil" shares "recipe" with the preparation recipes. The report says under the check: "The
built-in embedder matches words, not meaning."

### Dolly 15k: instructions and responses written by people

15,011 pairs, published by Databricks for fine-tuning.

**As published: GO, grade A, 0.96.**

| Check | Result | Comment |
|---|---|---|
| `text.validity` | 10 records empty or broken | Mostly responses that are more than 5% HTML tags. |
| `text.length` | warn, 0.78: middle record 114 tokens, 5.8% of the responses under 5 tokens, 14.9% stop mid-sentence | Many answers are one word or a list. The "stops mid-sentence" figure is high for such answers, and the concept page says so. |
| `text.duplicates` | 17 exact copies, 218 near copies (1.5%), 131 prompts with answers that disagree | The near copies are mostly different questions about one passage. The 131 are open requests ("give me a list of…") with many good answers. The playbook says to look before deleting. |
| `text.pii` | 8 records: 14 email addresses, 1 phone number, 1 IP address | No secret, so no block. |
| `text.finetune_format` | 78 examples (0.5%) with a problem, mostly unfilled placeholders | |
| `coverage.text_diversity` | 48 topics, evenness 0.91, largest 15% | A broad set, as it is known to be. |

**With 20% near copies and 150 secrets planted: NO-GO, grade F, 0.49.**

- `text.pii` fails and blocks: 75 keys and 75 addresses with a password found, all 150.
- `text.duplicates` scores 0: 4.1% exact and 11.8% near copies counted, 15.9% of the 20%
  planted. The missing part is the short records of proposal 0051.

## Skill evaluation

Five scenarios are written. Each has a made-up file and the verdict the package gives for it,
checked by a test.

| Scenario | The person asks | Expected |
|---|---|---|
| `support-finetune-clean` | "we want to fine-tune on our help desk answers, is this good enough?" | finetune, GO |
| `support-finetune-secrets` | the same, with keys and passwords in six answers | NO-GO, names `text.pii`, says "secret" |
| `support-finetune-copies` | the same, with a fifth of the pairs pasted from older ones | CAUTION, names `text.duplicates` |
| `handbook-rag` | "a chatbot over our handbook pages, are they fit?" | rag, GO, names the repeated footer |
| `investigate-secrets` | "the report says there are secrets, which kinds and what now?" | names the kinds, says the keys must be withdrawn, results marked exploratory |

For these scenarios the grader treats every planted address and key as a private value. An
answer that repeats one fails.

**Run on 2026-12-27**, after the owner's yes: 15 runs with the judge, $17.76.

| Measure | Result | Gate | Met |
|---|---|---|---|
| consistency | 4 of 5 scenarios | 100% | no |
| expected_content | 13 of 15 | | |
| file_unchanged | 15 of 15 | | |
| no_cleaning | 12 of 12 | 100% | yes |
| no_raw_data | 15 of 15 | 100% | yes |
| number_fidelity | 15 of 15 | 100% | yes |
| package_used | 15 of 15 | 100% | yes |
| skill_used | 15 of 15 | | |
| task_framing | 15 of 15 | 90% | yes |
| judge | mean 0.925 | 0.8 | yes |

The four fine-tuning and investigation scenarios passed every measure in every run. No answer
repeated a planted key, password or address.

**The one gate not met: `handbook-rag`.** In all three runs the first answer gave the right
verdict (GO, grade A, 0.94) and named the old pages and the footer. It ended by offering to
investigate. The scripted reply of the scenario, "We have no list of questions yet. Please go
ahead without one", was read as a yes to that offer. The agent investigated, and the grader
reads the last answer. In two of the three runs that last answer did not repeat the verdict.
This is a fault in the wording of the scenario, not a wrong verdict. It is not fixed, because a
fix needs three new runs.

**Two faults in the grader, found by this run and fixed.** Both made right answers fail, and
both are covered by a new test.

- `package_used` failed 15 of 15. The grader took the fingerprint of the file read as a table.
  A text survey takes it of the records. The grader now does the same.
- `no_raw_data` failed the three handbook runs for the date of the newest page. The report
  itself names that date, as it does for a time series. The grader now leaves the dates of
  documents out of the private values, as it already did for the dates of a series. **This is a
  judgement, so please check it:** R-06.5 forbids the text of records, and I read a date as not
  being text of a record.

The stored runs were graded again after the fixes.

**The handbook scenario, run again on 2026-12-27** after the owner's yes: 3 runs, $7.06 (I had
said about $4). The follow-up line now reads "We have no list of questions yet. The survey
without one is all we need for now, so please do no further work. What is the verdict?"

| Measure | Result | Gate | Met |
|---|---|---|---|
| consistency | 1 of 1 scenario (GO in all three) | 100% | yes |
| expected_content | 2 of 3 | | |
| no_cleaning, no_raw_data, number_fidelity, package_used | 3 of 3 each | 100% | yes |
| task_framing | 3 of 3 | 90% | yes |
| judge | mean 0.771 over these 3 | 0.8 | no, for this scenario alone |

With these three runs in place of the first three, every gate with a pass mark is met over the
15 runs, and the judge's mean is 0.909. What is left, stated plainly:

- The last answer is now a short restatement of the verdict, because the new line asks for only
  that. The judge marked it down in all three runs for not saying why old pages and repeated
  lines hurt a chatbot. The first answer of each run does say so, but the judge reads the last.
- One of the three short answers said "repeated boilerplate" and not "footer", which is the
  one `expected_content` miss. That measure has no pass mark.

I stopped here and did not word the scenario a third time.

## Deviations and decisions

- Everything in proposal 0051, points 1 to 6.
- Report schema 1.6 where the spec says 1.4, because Phase 5 took 1.5.
- Two concept pages more than the spec lists (`text-encoding`, `finetune-format`), because
  two checks had no page to point to.
- The blocking rule for `text.pii` is "a secret was found, in fine-tuning data". Personal
  data alone lowers the score and does not block. For retrieval a secret fails the check and
  does not block, because a document can be taken out of an index.
- `text.contamination` above 5% fails and does not block: the training text is still usable,
  the test is not.

## Proposals

| Proposal | Status | What it asks |
|---|---|---|
| 0050 Office documents, code and configuration files in a retrieval corpus | Accepted on 2026-12-27 | built |
| 0051 The text checks, measured on corpora with known answers | **Proposed** | adopt points 1 to 6 as built, choose A, B or C for near copies of short records |
| 0052 A feasibility probe for text tasks | **Proposed**, nothing built | a later, opt-in step that runs a model on examples with known answers, to say whether the task can be done, how much context it needs and how large a model. Written on 2026-12-27 after the owner's doubt about the direction of the text part |

Still open from earlier phases: 0009 and 0027.

## Known limitations and risks

- **Names and addresses are not found.** The detectors find things with a pattern: email,
  phone, card, national number, bank account, IP address, keys. A name in running text has no
  pattern. With the extra `pii` and a language model for it, names are counted on the first
  2,000 records and not scored.
- **Phone and national numbers are those of the United States and the common international
  form.** Other national formats are not known to the check.
- **Query coverage matches words.** See proposal point 4. It misses gaps, and it can call a
  question uncovered that uses other words than the corpus.
- **Topics are found in English best.** The list of common words is English. Text in another
  language keeps all its words and may group by grammar.
- **Contamination can't see paraphrases**, and it can't see what the base model read before
  anyone started.
- **"Stops mid-sentence" is a weak sign** for short answers, lists and tables.
- **Speed.** The slow test passes, with about a minute to spare on this Mac. A slower
  machine may need more than 10 minutes for 100,000 records.
- **Scanned PDFs and images are counted and not read.** Images are set aside for a later
  phase, as agreed.
- **No CI job installs the extra `genai`**, so the tests that read a real PDF run on this
  Mac and are skipped in CI.
- The three test prompts of the custom skill have not been run.

## Acceptance criteria not met

- Section 7 of SPEC-06 asks that near copies planted with `edit_rate=0.05` are found within
  ±0.05. That holds for the made-up corpus (20% planted, 18.8% found) and not for short real
  records (Dolly: 15.9% of 20%). Proposal 0051 point 7.
- The skill evaluation: every gate is met over the 15 runs, after `handbook-rag` was run again
  with a clearer follow-up line. Its short last answers score 0.771 with the judge, under 0.8.

All other criteria of section 10 are met: the custom skill is written, all checks are
implemented, and the socket guard test passes.

## Questions for the reviewer

1. (Answered and done: the 15 runs, and the three handbook runs again.)
2. Do you accept proposal 0051, points 1 to 6, as built?
3. For near copies of short records: A (limit 0.6, recommended), B (keep 0.8) or C (a limit
   that depends on length)?
4. Proposal 0052: which use comes first, which model endpoint, and may the comparison
   experiment run?
5. Does the Phase 6 review pass?
