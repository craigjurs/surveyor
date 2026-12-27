# Chunks, tokens and documents fit for retrieval

## In one sentence

A retrieval system (RAG, retrieval-augmented generation) cuts every document into chunks of a
few hundred tokens, finds the chunks nearest to a question and hands them to a language model,
so what counts is the quality of the chunks and not of the documents as you see them.

## Analogy

A reference desk that answers by photocopying one page and handing it over. If the page starts
mid-sentence, is half letterhead, or comes from the 2019 edition, the visitor gets a poor
answer however good the book is.

## How Surveyor uses it

**Tokens.** A language model reads tokens, pieces of words. In English one token is about
three quarters of a word, so 512 tokens are close to 380 words, a bit less than a printed
page. Surveyor counts with the `tiktoken` library when it is installed and its vocabulary is
on the machine. Otherwise it estimates from words and characters, and the report says which
(`token_method`).

**Chunks.** Surveyor does not cut your documents. It works out how many chunks a splitter
would make with `chunk_tokens = 512` and `chunk_overlap = 64`: a document of 513 tokens gives
2 chunks, one of 960 gives 2, one of 961 gives 3. The overlap repeats the last 64 tokens of a
chunk at the start of the next, so that a sentence on the border is whole in one of them.

Two checks look at a corpus with the eyes of a retrieval system.

`text.length`, for the task `rag`:

- **Too short:** documents under 50 tokens. A title page or a stub can match a question well
  and holds no answer.
- **Cut off:** documents of more than 20 tokens that don't end on a full stop or other
  closing mark. Code, configuration files, workbooks and slides are not judged this way.
- **Expected chunks:** the size of the index you will build.

`text.rag_corpus`:

| Part | Weight | What it measures |
|---|---|---|
| Details | 25% | The share of documents with both a title and a source |
| Age | 15% | The share of dated documents older than `stale_days` (730 days) |
| Boilerplate | 30% | The share of lines that repeat across documents |
| Empty pages | 30% | The share of pages or slides with fewer than 50 characters |

The sum is then multiplied by a factor for files that could not be read: 1 when at most 2% of
the files in the folder are unread, 0 when half are. A corpus you could only half read gets no
good score for the half you saw.

**Boilerplate** is any line of at least 20 characters that appears in 30% of the documents or
more (and in at least 5): letterheads, footers, legal notes, navigation. Such lines end up in
many chunks, make unrelated chunks look alike, and take space from content. They are the one
kind of text from records that the report shows, cut at 80 characters, because a line shared
by a third of all documents is a template and not anybody's content.

**Empty pages** are the mark of a scan. A PDF made by a scanner holds pictures of pages and no
text. To a retrieval system such a document does not exist.

**Files not read** are counted by reason: password-protected, damaged, an old Office format
(`.doc`, `.xls`, `.ppt`), too large, or a type Surveyor does not know.

## How to read the number

- **`expected_chunks`:** multiply by the cost of embedding one chunk to estimate the index.
- **`boilerplate_share` above 10%:** strip the template before indexing.
- **`empty_page_share` near 1 for PDFs:** scans. Run text recognition (OCR) first.
- **`metadata_completeness` below 1:** some answers can't be given with a source.
- **`staleness`:** the share of dated documents that are old. It is 0 when no document has a
  date, and then `n_dated` is 0 too. Read the two together.
- **`unread_share`:** read this first. With many unread files, nothing else in the report
  describes your corpus.

## Pitfalls

- **512 and 64 are common values, not yours.** Set `[genai] chunk_tokens` and `chunk_overlap`
  to what your system uses.
- **Old is not wrong.** A law from 1990 may be in force. `stale_days` is a prompt to look.
- **A record is what you give Surveyor.** Give it whole documents and it measures whole
  documents. To measure chunks, cut first and survey the chunks.
- **Tables and slides.** A workbook becomes rows of text and a slide a few lines. They are
  read, and a retrieval system often finds them hard to use anyway.
- **The check does not test retrieval.** It says whether the raw material is sound. Whether
  the right chunk is found for a question is tested with questions:
  [query coverage](query-coverage.md) is a first step.

## Further reading

- Lewis and others (2020), "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks":
  <https://arxiv.org/abs/2005.11401>
- Gao and others (2023), "Retrieval-Augmented Generation for Large Language Models: A Survey":
  <https://arxiv.org/abs/2312.10997>
- Hugging Face, "Summary of the tokenizers", on how text becomes tokens:
  <https://huggingface.co/docs/transformers/tokenizer_summary>
- Reference pages: [length of the records](../checks/text.length.md),
  [shape of the documents for retrieval](../checks/text.rag_corpus.md)
