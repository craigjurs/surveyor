# The nine text checks: measure, anchors, evidence

`ramp(x, good, bad)` is 1 at `good`, 0 at `bad`, and a straight line between. All anchors are
in `src/surveyor/scoring/rubrics.toml` or the check's parameters. Evidence fields that end in
`_indexes` are record indexes, never text.

| Check | Tasks | Measure | Score | Key evidence |
|---|---|---|---|---|
| `text.validity` | both | share of records that are empty, mojibake, hold a replacement or control character, or are more than 5% tags | `ramp(bad_share, 0.005, 0.10)` | `by_problem`, `mixed_script_records`, `example_indexes` |
| `text.length` | both | tokens for each record; too short, too long, cut off | 0.4 short `ramp(0.01, 0.15)` + 0.3 long `ramp(0.01, 0.10)` + 0.3 cut off `ramp(0.05, 0.40)`. Retrieval: short is under 50 tokens, long is not judged, chunk count reported | `token_quantiles`, `expected_chunks`, `token_method` |
| `text.duplicates` | both | exact copies by hash, near copies by MinHash (5-word runs, Jaccard at least 0.8) | `ramp(exact + near, 0.01, 0.15)` | `largest_groups`, `conflicting_prompts` |
| `text.pii` | both | share of records with a finding of nine kinds | `ramp(record_share, 0.001, 0.05)`. Any secret: FAIL, and blocking for fine-tuning | `findings_by_type`, `masked_examples`, `n_secrets` |
| `text.finetune_format` | finetune | share with a format problem, share of refusals | 0.7 `ramp(bad_share, 0.005, 0.10)` + 0.3 `ramp(refusal_share, 0.02, 0.20)` | `by_problem`, `response_to_prompt_tokens` |
| `text.rag_corpus` | rag | details 0.25, age 0.15, boilerplate 0.30, empty pages 0.30 | the blend times `ramp(unread_share, 0.02, 0.50)` | `files_not_read`, `boilerplate_lines`, `empty_page_share` |
| `text.contamination` | both, needs `eval_data` | share of test records with an exact or near match in the corpus | `ramp(share, 0.0, 0.05)`. Above 0.05: FAIL, not blocking | `n_exact`, `n_near`, `eval_indexes` |
| `coverage.text_diversity` | both | topics by k-means cells joined when their centres agree, entropy and largest share | 0.6 `ramp(entropy, 0.85, 0.50)` + 0.4 `ramp(largest_share, 0.15, 0.50)` | `n_topics`, `topics` with `top_terms` |
| `coverage.text_queries` | both, needs `queries` or `topics` | share of questions whose best similarity is below a reference measured on the corpus | `ramp(uncovered_share, 0.05, 0.40)` | `uncovered`, `reference_similarity`, `support_depth_quantiles` |

## The parts under the checks

| Part | File | What to know |
|---|---|---|
| Loaders | `src/surveyor/text/loaders.py`, `office.py` | Folder, file of records, table, list. Counts files not read by reason. An `instruction` with a `context` or `input` field is one prompt. |
| Tokens | `src/surveyor/text/tokens.py` | `tiktoken` only when its vocabulary is on the machine, else an estimate. The report says which. |
| Embedder | `src/surveyor/text/embed.py` | LSA by default: TF-IDF of words and pairs without common English words, 256 SVD directions, length 1. `known_share` corrects for words the corpus never uses. |
| MinHash | `src/surveyor/text/minhash.py` | 128 values, 32 bands of 4, BLAKE2b. |
| Detectors | `src/surveyor/text/pii.py` | Pattern, then a test (Luhn, mod-97, ranges). `mask` for examples. |
| Shared | `src/surveyor/checks/text/_shared.py` | The embedding and the signatures are computed once and cached. |

## Where a finding goes next

Each check names a playbook in `skills/surveyor-investigate/references/playbooks/`
(`text-validity`, `text-length`, `text-duplicates`, `text-pii`, `text-topics`, `text-queries`,
`text-format`, `text-rag-corpus`, `text-contamination`) and concept pages in `docs/concepts/`.
