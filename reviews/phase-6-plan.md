# Phase 6 plan: text for fine-tuning and retrieval (SPEC-06)

Branch `phase-6-genai`. Package 0.5.0, report schema 1.6, rubric unchanged unless a
proposal says otherwise.

## Order of work

1. The skill `genai-dataset-evaluation` under `.claude/skills/` (build instructions).
2. `surveyor.text`: records and corpus, token counts, loaders for tables and for folders
   (text, Markdown, HTML, PDF, and by proposal 0050 Word, PowerPoint, Excel, code and
   configuration files), the `lsa` embedder and the optional sentence-transformers one,
   MinHash with LSH, and the detectors for personal data and secrets.
3. `SurveyContext.text_corpus`, the task fields, `survey(..., queries=, topics=, eval_data=)`
   and the command line options, each with a parity test.
4. The nine checks under `surveyor.checks.text`.
5. `make_corpus` and its `with_*` helpers in `surveyor.testing.synth`, and the tests of
   SPEC-06 section 7, with a guard that fails a test on any network call.
6. Concept pages, check pages, skill content (playbooks, task mapping, four scenarios).
7. Calibration: synthetic corpora offline, Dolly 15k with the owner's yes of 2026-12-27.
8. Review packet with a walkthrough on a folder of real documents.

## Spec questions

- Proposal 0050 (Accepted 2026-12-27): Office, code and configuration files.
- The report schema is at 1.5 since Phase 5, so SPEC-06 section 6 ("schema 1.4") becomes 1.6.
- `TaskSpec` requires `text` for both tasks today. A file of prompt and response pairs or of
  chat messages has no single text field, so the requirement has to go.
- What the Phase 1 quality checks make of the small metadata table. To be measured.

These go into one proposal of small gaps, with numbers, as in Phases 4 and 5.
