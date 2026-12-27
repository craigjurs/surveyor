"""coverage.text_queries: can the corpus answer what users will ask? (SPEC-06 4.5.6)."""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import TASKS, corpus_of, embedded
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import matmul
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.text.embed import Matrix

REFERENCE_RECORDS = 5_000
SEARCH_RECORDS = 200_000
REFERENCE_QUANTILE = 0.10
SHOWN = 50
_BLOCK = 2_000
MIN_WORDS, MAX_WORDS = 4, 20


def similarities(embedder: Any, texts: list[str], matrix: Matrix) -> Matrix:
    """Cosine similarity of every text to every record. Words that the corpus never uses
    can't be placed, so they must not count as close (proposal 0051)."""
    sims = matmul(embedder.embed(texts), matrix.T)
    known = getattr(embedder, "known_share", None)
    if known is not None:
        sims *= known(texts)[:, None]
    return sims


def reference_similarity(
    embedder: Any,
    texts: list[str],
    matrix: Matrix,
    rows: npt.NDArray[np.intp],
    words: int,
    rng: np.random.Generator,
) -> float:
    """How close a question about something the corpus does cover gets to a record.

    From each of ``rows`` a run of ``words`` words is cut at a random place: a stand-in for a
    question on that record's subject, as short as the real questions are. Its similarity to
    the nearest *other* record is measured, and the 10th percentile of these is the level a
    real question has to reach. Comparing whole records with each other instead (SPEC-06 as
    written) sets a level that a short question can't reach when records are long: see
    proposal 0051 for the numbers.
    """
    pieces = []
    for row in rows:
        tokens = texts[row].split()
        start = int(rng.integers(0, max(1, len(tokens) - words + 1)))
        pieces.append(" ".join(tokens[start : start + words]))
    best = np.empty(len(rows))
    for start in range(0, len(rows), _BLOCK):
        block = rows[start : start + _BLOCK]
        sims = similarities(embedder, pieces[start : start + _BLOCK], matrix)
        sims[np.arange(len(block)), block] = -np.inf
        best[start : start + _BLOCK] = sims.max(axis=1)
    return float(np.quantile(best, REFERENCE_QUANTILE))


@register_check
class TextQueries(Check):
    id = "coverage.text_queries"
    version = "1.0.0"
    investigate = ("text-queries",)
    category = "coverage"
    title = "Coverage of the questions you expect"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Takes the questions and topics you expect from users, and for each one looks for "
        "the record that is closest to it in meaning. A question is covered when that record "
        "is as close to it as the records of the corpus usually are to each other.",
        why="This is the direct test of fit for purpose: the corpus may be large and clean and "
        "still say nothing about what your users will ask.",
        bad_means="For a share of your questions the corpus holds nothing close. A search "
        "would come back empty-handed, and a tuned model would have to guess.",
        analogy="Before opening a help desk you read out the fifty questions you expect and "
        "check that somebody in the room can answer each. The ones met with silence are the "
        "gaps.",
        learn_more=["query-coverage", "embeddings"],
    )
    config_defaults = {"good_share": 0.05, "bad_share": 0.40}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        corpus = corpus_of(ctx)
        probes = [("query", q) for q in corpus.queries] + [("topic", t) for t in corpus.topics]
        if not probes:
            return self.skip(
                "needs the questions or topics you expect (queries=... or topics=... in "
                "Python, --queries or --topics on the command line)"
            )
        if len(corpus) < 2:
            return self.skip("needs at least 2 records")
        found = embedded(ctx)
        matrix, n = found.matrix, len(corpus)
        texts = corpus.texts
        rng = ctx.rng_for(self.id)
        note: dict[str, Any] = {}
        if n > SEARCH_RECORDS:
            kept = np.sort(rng.choice(n, size=SEARCH_RECORDS, replace=False))
            matrix = matrix[kept]
            texts = [texts[i] for i in kept]
            note = {"sampled": True, "sample_rows": SEARCH_RECORDS, "total_rows": n}
        size = len(matrix)
        rows = (
            np.sort(rng.choice(size, size=REFERENCE_RECORDS, replace=False))
            if size > REFERENCE_RECORDS
            else np.arange(size)
        )
        asked = [text for _, text in probes]
        words = int(np.clip(np.median([len(text.split()) for text in asked]), MIN_WORDS, MAX_WORDS))
        s_ref = reference_similarity(found.embedder, texts, matrix, rows, words, rng)
        sims = similarities(found.embedder, asked, matrix)
        best = sims.max(axis=1)
        depth = (sims >= s_ref).sum(axis=1)
        uncovered = best < s_ref
        share = float(uncovered.mean())
        rag = ctx.task.type is TaskType.RAG
        listed = [
            {
                "index": i,
                "kind": probes[i][0],
                "text": probes[i][1],
                "best_similarity": float(best[i]),
            }
            for i in np.flatnonzero(uncovered)[:SHOWN].tolist()
        ]
        evidence: dict[str, Any] = {
            "n_probes": len(probes),
            "n_queries": len(corpus.queries),
            "n_topics": len(corpus.topics),
            "embedder": found.embedder.name,
            "reference_similarity": s_ref,
            "reference_piece_words": words,
            "uncovered_share": share,
            "n_uncovered": int(uncovered.sum()),
            "uncovered": listed,
            "best_similarity_quantiles": {
                f"p{q}": float(v)
                for q, v in zip((10, 50, 90), np.percentile(best, (10, 50, 90)), strict=True)
            },
            **note,
        }
        advice = []
        if uncovered.any():
            advice.append(
                "Read the uncovered questions in the evidence. Add text that answers them, or "
                "decide that the product does not serve them and say so to its users."
            )
        if rag:
            single = (depth == 1) & ~uncovered
            evidence["single_source_probes"] = int(single.sum())
            evidence["support_depth_quantiles"] = {
                f"p{q}": float(v)
                for q, v in zip((10, 50, 90), np.percentile(depth, (10, 50, 90)), strict=True)
            }
            if single.any():
                advice.append(
                    f"{count(int(single.sum()), 'question')} rest on a single record. If that "
                    "record is wrong or goes missing, there is no second source."
                )
        if found.embedder.name == "lsa" and uncovered.any():
            advice.append(
                "The built-in embedder matches words, not meaning. A question in other words "
                "than the corpus uses can count as uncovered: try the words of the corpus, or "
                "a sentence-transformers embedder."
            )
        return self.result(
            score=ramp(share, good=p["good_share"], bad=p["bad_share"]),
            summary=f"{int(uncovered.sum()):,} of the {len(probes):,} expected questions and "
            f"topics ({percent(share)}) {'has' if uncovered.sum() == 1 else 'have'} nothing close "
            "in the corpus."
            if uncovered.any()
            else f"All {len(probes):,} expected questions and topics have a record close to them.",
            evidence=evidence,
            recommendations=advice,
        )
