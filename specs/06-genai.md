---
spec_id: SPEC-06
title: Text corpora for fine-tuning and retrieval (RAG)
version: 1.1.0
status: Approved
depends_on: [SPEC-00@^3, SPEC-01@^3, SPEC-02@^2, SPEC-03@^1, SPEC-04@^1]
last_updated: 2026-12-12
---

# SPEC-06 GenAI datasets

## 1. Purpose

Judge text datasets for two GenAI jobs:
- **finetune**: instruction or chat examples (prompt and response pairs, or message lists) and
  plain text corpora for continued training.
- **rag**: a document corpus that a retrieval system will search.

The same ideas as the tabular phases carry over: quality (empty, broken, duplicate records),
coverage (does the corpus cover the topics and questions it must serve?) and information (how
diverse is it?). Coverage reuses the Sobol idea with a twist: the user's expected questions act
as the probes.

**Before starting this phase**, the build agent writes the custom skill
`genai-dataset-evaluation` (see the build agent prompt) and records it in the review packet.

## 2. Scope

**In scope:** text loaders, record normalisation, an embedder interface with a deterministic
default, eight text checks, PII and secret detection, optional eval-set contamination.

**Out of scope:** toxicity and bias classifiers (future; need models and careful evaluation),
image or audio data, calling any external API.

## 3. Requirements

- **R-06.1** All processing is local. No network call is made by any check. Optional embedding
  models must already be downloaded or are downloaded only when the user opts in with
  `[genai] embedder = "sentence-transformers:<name>"`.
- **R-06.2** Loaders per 4.1 normalise every input into a `TextRecord` list.
- **R-06.3** `Embedder` protocol per 4.3, with the default `lsa` embedder needing only
  scikit-learn.
- **R-06.4** Checks in 4.5 implemented as specified.
- **R-06.5** Reports never contain any raw text from records, except
  masked PII examples per 4.5.4 and n-gram boilerplate lines that appear in ≥ 30% of documents
  (those are templates, not content; still truncated to 80 characters). Record identifiers appear
  as record indexes.
- **R-06.6** A finetune or rag survey of 100,000 records of ~300 tokens finishes in under 10
  minutes with the `lsa` embedder (`slow` benchmark).

## 4. Design and algorithms

### 4.1 Loading

Inputs:
- JSONL / JSON / CSV / Parquet with a text field (`text=`), or pair fields (`prompt=`,
  `response=`; default names tried: `prompt|instruction|input|question` and
  `response|output|completion|answer`), or chat format (`messages` list of `{role, content}`).
- A directory of documents for rag: `.txt`, `.md`, `.html`/`.htm` (tags stripped with the standard
  library `html.parser`, script and style removed), `.pdf` (extra `genai`, via `pypdf`;
  per-page text kept for extraction-quality metrics), `.docx` is out of scope in 1.0.0.

`TextRecord` fields: `index`, `kind` (`text` | `pair` | `chat` | `document`), `text` (the
concatenation used for embedding: for pairs `prompt + "\n\n" + response`; for chat the messages
joined with role prefixes), `prompt`, `response`, `messages`, `source` (file name for documents),
`metadata` (other fields), `pages` (pdf page texts).

A `TextCorpus` wraps the records plus derived arrays (token counts, hashes) and is cached under
`cache_keys.TEXT_CORPUS`.

How text fits the tabular context: for `finetune` and `rag`, `ctx.data` is a DataFrame with one
row per record and columns `kind`, `source`, plus flattened metadata fields. The raw text fields
(`text`, `prompt`, `response`, `messages`, `pages`) live only in `ctx.text_corpus` (a new optional
context attribute; MINOR addition to SPEC-00). The requirement `"text"` is met when
`ctx.text_corpus` is not None. Phase 1 quality checks therefore judge the metadata, and
`quality.size` counts records.

### 4.2 Token counts

If `tiktoken` is installed, use encoding `cl100k_base`; else estimate `max(word_count × 1.3,
char_count / 4)` rounded. Evidence states which method was used.

### 4.3 Embedders

```python
class Embedder(Protocol):
    name: str
    def fit(self, texts: Sequence[str]) -> None: ...
    def embed(self, texts: Sequence[str]) -> np.ndarray: ...   # L2-normalised rows
```

- `lsa` (default): `TfidfVectorizer(sublinear_tf=True, ngram_range=(1, 2), min_df=2,
  max_df=0.95, max_features=50_000, strip_accents="unicode")` → `TruncatedSVD(n_components=256,
  random_state=...)` → L2 normalise. Fit on up to 50,000 records (seeded sample), embed all.
- `sentence-transformers:<model>` (extra `genai`): batch size 64, `normalize_embeddings=True`.

Embeddings cached under `cache_keys.TEXT_EMBEDDINGS`.

Similarity thresholds depend on the embedder, so text coverage checks use thresholds relative to
the corpus's own nearest-neighbour similarity distribution, never fixed cosine values.

### 4.4 Near-duplicate machinery (MinHash LSH, implemented in-house)

- Normalise: lowercase, Unicode NFKC, collapse whitespace, strip punctuation.
- Shingles: word 5-grams (character 5-grams for records with < 5 words).
- Stable hashing: `int.from_bytes(hashlib.blake2b(shingle.encode(), digest_size=8).digest(),
  "little")`. Never Python's built-in `hash` (it is salted per process).
- 128 permutations: `h_i(x) = (a_i × x + b_i) mod p` with `p = 2^61 − 1`, `a_i, b_i` drawn from
  the check's seeded generator. Signature = min over shingles.
- LSH: 32 bands × 4 rows (detects Jaccard ≳ 0.8 with high probability). Candidate pairs verified
  by estimated Jaccard (signature agreement) ≥ `near_dup_jaccard` (0.8).
- Duplicate clusters via union-find.

### 4.5 Checks

Category `text`, `applies_to = {finetune, rag}` unless stated, `requires = {"text"}`. The two
semantic coverage checks (4.5.5 and 4.5.6) use category `coverage`, and their IDs use the
`coverage.` family so they sit next to the tabular coverage checks.

#### 4.5.1 text.validity (v1.0.0)

Per record flags: empty or whitespace-only; replacement character `U+FFFD` present; mojibake
pattern (regex for common UTF-8-as-Latin-1 sequences such as `Ã[\x80-\xBF]`, `â€`); control
characters other than `\t\n\r`; markup residue (share of characters inside `<...>` tags > 5% for
non-HTML-sourced text); mixed scripts (more than one of Latin, Cyrillic, Greek, Arabic, Hebrew,
CJK, Devanagari each covering ≥ 20% of letters, determined with `unicodedata.name` prefixes).

`bad_share` = records with any of the first five flags.
Score: `ramp(bad_share, good=0.005, bad=0.10)`. Mixed script is reported, not scored.

#### 4.5.2 text.length (v1.0.0)

Token count distribution (quantiles 1, 5, 25, 50, 75, 95, 99).
- finetune: `too_short` = response (or text) < `min_tokens` (5); `too_long` = whole record >
  `max_tokens` (4096).
- rag: `too_short` = document < 50 tokens; long documents are fine; report expected chunk count
  with `chunk_tokens` (512) and `chunk_overlap` (64): `ceil((t − overlap) / (chunk − overlap))`.
- `truncation_share`: records whose text (or response) ends without terminal punctuation
  `[.!?。！？"')\]]` and is longer than 20 tokens.

Score: `blend([(ramp(too_short_share, 0.01, 0.15), 0.4), (ramp(too_long_share, 0.01, 0.10),
0.3), (ramp(truncation_share, 0.05, 0.40), 0.3)])` (rag: too_long term dropped, renormalised).

#### 4.5.3 text.duplicates (v1.0.0)

- `exact_share`: records whose normalised text hash (blake2b of the normalised string) matches an
  earlier one.
- `near_share`: records in near-duplicate clusters (4.4) beyond the first member of each cluster.
- finetune pairs: `conflicting_prompts` = exact-duplicate prompts with responses whose MinHash
  Jaccard < 0.5.

Score: `ramp(exact_share + near_share, good=0.01, bad=0.15)`. Evidence: cluster count, largest
clusters (sizes and member indexes, no text).

#### 4.5.4 text.pii (v1.0.0) — blocking for secrets

Detectors (regex plus validation):

| Type | Rule |
|---|---|
| email | RFC-5322-lite regex |
| phone | E.164 (`\+[1-9]\d{7,14}`) and NANP patterns with separators |
| credit_card | 13–19 digits with optional separators, Luhn-valid, known IIN prefixes |
| us_ssn | `\d{3}-\d{2}-\d{4}` excluding area 000, 666, 900–999, group 00, serial 0000 |
| iban | country code + 2 check digits + up to 30 alphanumerics, mod-97 = 1 |
| ip_address | IPv4 (each octet ≤ 255, excluding 0.0.0.0 and version-like strings preceded by "v") and IPv6 |
| secret_key | known prefixes (`AKIA[0-9A-Z]{16}`, `ghp_[A-Za-z0-9]{36}`, `sk-[A-Za-z0-9_-]{20,}`, `xox[baprs]-`), PEM headers `-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----` |
| high_entropy_token | tokens ≥ 32 chars from `[A-Za-z0-9+/=_-]` with Shannon entropy > 4.0 bits/char, not all hex of length 32/40/64 inside obvious hash contexts (`sha`, `md5`, `commit`) |
| url_credentials | `scheme://user:pass@host` |

With extra `pii`, Presidio adds `PERSON`, `LOCATION`, `DATE_TIME` (counts only, lower
confidence; reported separately).

Evidence: counts per type, `record_share` with any PII, up to 3 masked examples per type
(mask: keep first and last character of each `@`/`.`-separated part, replace the rest with `*`;
digits replaced by `#` except the last 2), record indexes (first 50).

Score: `ramp(record_share, good=0.001, bad=0.05)`. Any `secret_key` or `url_credentials` → FAIL,
blocking for finetune (training on secrets can leak them), FAIL non-blocking for rag.

#### 4.5.5 coverage.text_diversity (v1.0.0)

On embeddings:
- Effective rank of the embedding matrix (reuse `info.spectrum` maths on centred embeddings,
  sample 20,000).
- Topic structure: `KMeans(k = clip(round(sqrt(n / 2)), 5, 50), n_init=5)`; topic share entropy
  normalised by `log k` (`topic_entropy`); share of records in the largest topic
  (`largest_topic_share`).
- Outlier records: distance to own centroid above the 99th percentile; reported, not scored.
- Top terms per topic (from TF-IDF centroid weights; terms, not sentences; these are vocabulary
  so they are allowed in evidence; drop terms appearing in < 5 records).

Score: `blend([(ramp(topic_entropy, good=0.85, bad=0.50), 0.6), (ramp(largest_topic_share,
good=0.15, bad=0.50), 0.4)])`. Category `coverage` (it is semantic coverage).

#### 4.5.6 coverage.text_queries (v1.0.0) — needs user probes

The GenAI version of Sobol probes. Enabled when the user passes `queries=` (list of expected user
questions or tasks; file path or list) and/or `topics=` (list of short topic descriptions).

1. Embed probes with the corpus embedder (`lsa` uses the fitted vectoriser).
2. Corpus reference: for 5,000 sampled records, cosine similarity to their nearest other record;
   `s_ref = quantile(nn_sims, 0.10)`.
3. For each probe, max cosine similarity to any record (exact search for n ≤ 200,000, else
   sklearn `NearestNeighbors` on a 200,000 sample with a note). `uncovered` if max sim < `s_ref`.
4. For rag also report, per probe, the number of records with sim ≥ `s_ref` (support depth);
   depth 1 means a single point of failure.

`uncovered_share` = uncovered probes / probes. Score: `ramp(uncovered_share, good=0.05,
bad=0.40)`. Category `coverage`. Evidence lists uncovered probes by their index **and text**
(probe text is user-supplied, not dataset content, so it is allowed).

#### 4.5.7 text.finetune_format (v1.0.0) — finetune only

- pairs: missing prompt or response share; response/prompt token ratio quantiles.
- chat: role validity (optional single leading `system`, then alternating `user`/`assistant`,
  ending with `assistant`); empty messages; unknown roles.
- template artefacts: unfilled placeholders (`\{\{?\s*\w+\s*\}?\}`, `<PLACEHOLDER>`), special
  tokens (`<|endoftext|>`, `<|im_start|>`, `[INST]`, `</s>`) inside content.
- refusal and boilerplate rate: responses matching a list of patterns ("as an ai language model",
  "i cannot help with", "i'm sorry, but i can't") — case-insensitive.

`bad_share` = records with a structural problem (missing field, invalid roles, artefacts).
Score: `blend([(ramp(bad_share, 0.005, 0.10), 0.7), (ramp(refusal_share, 0.02, 0.20), 0.3)])`.

#### 4.5.8 text.rag_corpus (v1.0.0) — rag only

- `metadata_completeness`: share of documents with non-empty `title`, `source` and a date field
  (any metadata key matching `(?i)date|updated|modified|published`).
- `staleness`: share of dated documents older than `stale_days` (730) relative to the newest date
  in the corpus (not today's date, so results are reproducible).
- `boilerplate_share`: lines (stripped, ≥ 20 chars) appearing in ≥ 30% of documents; share of
  total characters they account for.
- PDF extraction quality: pages with < 50 characters (`empty_page_share`; high values suggest
  scanned PDFs that need OCR); mean characters per page.
- Near-duplicate documents (from 4.5.3) reported as "possible versions of the same document".

Score: `blend([(ramp(1 − metadata_completeness, 0.1, 0.7), 0.25), (ramp(staleness, 0.1, 0.6),
0.15), (ramp(boilerplate_share, 0.05, 0.30), 0.30), (ramp(empty_page_share, 0.02, 0.30),
0.30)])`, terms with no data removed and renormalised.

#### 4.5.9 text.contamination (v1.0.0) — optional

When `eval_data=` is given (same formats): share of eval records whose MinHash signature matches
any training record at Jaccard ≥ 0.8, plus exact-hash matches. Score: `ramp(share, 0.0, 0.05)`;
`share > 0.05` → FAIL (not blocking).

## 5. Configuration

```toml
[genai]
embedder = "lsa"
max_tokens = 4096
min_tokens = 5
chunk_tokens = 512
chunk_overlap = 64
near_dup_jaccard = 0.8
stale_days = 730
```

API additions: `survey(..., task="finetune" | "rag", text=..., queries=None, topics=None,
eval_data=None)`. CLI: `--queries FILE`, `--topics FILE`, `--eval FILE`, `--text-field`,
`--prompt-field`, `--response-field`, and `PATH` may be a directory for rag.

## 6. Evidence and output schema

`report.dataset` gains `text_stats` (record count, kind counts, token method, token quantiles).
Report schema 1.4 (additive).

## 7. Tests

`make_corpus(n, topics, seed)` builds synthetic records from topic vocabularies with templated
sentences (deterministic).

- validity: inject 10% mojibake and empty records → score ≤ 0.5.
- length: 20% one-word responses → flagged.
- duplicates: `with_near_dups(share=0.2, edit_rate=0.05)` → near_share within ±0.05 of planted;
  exact copies found.
- pii: `with_pii` planting each type; each detector finds ≥ 95% and the false positive rate on a
  clean corpus of 10,000 records is < 0.5%; a planted AWS key → blocking FAIL for finetune; no raw
  PII string appears in the JSON report (property test).
- diversity: corpus from 1 topic vs 10 topics → 10-topic corpus scores higher.
- query_coverage: queries about a topic absent from the corpus → uncovered; queries about present
  topics → covered.
- text.finetune_format: broken role orders and `<|endoftext|>` artefacts flagged.
- text.rag_corpus: documents with a shared 3-line footer → boilerplate found; pdf fixture with blank
  pages → empty_page_share high (pdf fixtures generated in tests with `pypdf` writer; skip if
  extra missing).
- contamination: eval set with 10% copies → share ≈ 0.10.
- Determinism: MinHash results identical across two processes (guards against salted hashing).

## 8. Calibration additions

Synthetic corpora (offline). Optional network datasets, cached under `~/.cache/surveyor/`:
`databricks/databricks-dolly-15k` (finetune, expect GO/CAUTION) via the `datasets` library if
installed, and a degraded copy with 20% near-duplicates and planted secrets (expect NO-GO).

## 9. Concept docs to write

`embeddings.md`, `lsa.md`, `minhash-lsh.md`, `pii-detection.md`, `topic-entropy.md`,
`query-coverage.md`, `rag-chunking.md`, `contamination.md`.

## 10. Acceptance criteria

- [ ] Custom skill written and referenced in the review packet.
- [ ] All checks implemented; no network calls (test with network disabled via a socket guard
      fixture).
- [ ] Section 7 tests pass.

## 11. Open questions

- Toxicity and demographic-balance checks would need classifiers; consider for 1.1 with an
  optional model and published evaluation.

## 12. Change log

- 1.0.0 (2026-12-12): initial version.
- 1.1.0 (2026-12-17): report schema number is 1.4 (proposal 0006).
