"""text.length: records too short to teach, too long to fit, or cut off (SPEC-06 4.5.2)."""

from __future__ import annotations

import math
import re

import numpy as np
import numpy.typing as npt

from surveyor.checks._common import percent
from surveyor.checks.text._shared import TASKS, corpus_of, examples
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType
from surveyor.text.records import PLAIN

_ENDS_WELL = re.compile(r"""[.!?。！？"')\]]\s*$""")  # noqa: RUF001
RAG_MIN_TOKENS = 50
CUT_OFF_ABOVE = 20
QUANTILES = (1, 5, 25, 50, 75, 95, 99)


def chunks(tokens: int, size: int, overlap: int) -> int:
    """Pieces of ``size`` tokens that share ``overlap`` tokens with the piece before."""
    return max(1, math.ceil((tokens - overlap) / (size - overlap))) if tokens > 0 else 0


@register_check
class Length(Check):
    id = "text.length"
    version = "1.0.0"
    investigate = ("text-length",)
    category = "text"
    title = "Length of the records"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Measures every record in tokens, the pieces of words that a language model reads, "
        "and counts the ones that are too short, too long, or that stop in the middle of a "
        "sentence.",
        why="A one-word answer teaches a model to answer in one word. A record longer than the "
        "model can read is cut, and what is cut is never learned. Text that stops mid-sentence "
        "was usually cut once already.",
        bad_means="Many records are too short to be useful, too long to fit, or were cut off.",
        analogy="Letters for a pigeon post: a blank slip carries nothing, and a scroll too "
        "heavy for the bird has to be torn before it flies.",
        learn_more=["rag-chunking"],
    )
    config_defaults = {  # noqa: RUF012
        "short_good": 0.01,
        "short_bad": 0.15,
        "long_good": 0.01,
        "long_bad": 0.10,
        "cut_good": 0.05,
        "cut_bad": 0.40,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        p, settings = self.params(ctx), ctx.config.genai
        corpus = corpus_of(ctx)
        records, tokens = corpus.records, corpus.tokens()
        rag = ctx.task.type is TaskType.RAG
        answers = tokens if rag else corpus.answer_tokens()
        short = answers < (RAG_MIN_TOKENS if rag else settings.min_tokens)
        long = np.zeros(len(records), dtype=bool) if rag else tokens > settings.max_tokens
        # Code, configuration and sheets don't end in a full stop (proposal 0050).
        judged = np.array([r.form == PLAIN for r in records], dtype=bool)
        cut = np.zeros(len(records), dtype=bool)
        for i, record in enumerate(records):
            if judged[i] and answers[i] > CUT_OFF_ABOVE:
                cut[i] = not _ENDS_WELL.search(record.text if rag else record.answer)
        short_share, long_share = float(short.mean()), float(long.mean())
        cut_share = float(cut[judged].mean()) if judged.any() else 0.0
        parts = [(ramp(short_share, good=p["short_good"], bad=p["short_bad"]), 0.4)]
        if not rag:
            parts.append((ramp(long_share, good=p["long_good"], bad=p["long_bad"]), 0.3))
        if judged.any():
            parts.append((ramp(cut_share, good=p["cut_good"], bad=p["cut_bad"]), 0.3))
        quantiles = np.percentile(tokens, QUANTILES)
        evidence = {
            "n_records": len(records),
            "token_method": corpus.token_method,
            "token_quantiles": {
                f"p{q}": float(v) for q, v in zip(QUANTILES, quantiles, strict=True)
            },
            "too_short_share": short_share,
            "too_long_share": long_share,
            "truncation_share": cut_share,
            "n_too_short": int(short.sum()),
            "n_too_long": int(long.sum()),
            "n_truncated": int(cut.sum()),
            "n_judged_for_truncation": int(judged.sum()),
            "short_below_tokens": RAG_MIN_TOKENS if rag else settings.min_tokens,
            "long_above_tokens": None if rag else settings.max_tokens,
            "example_indexes": examples(short | long | cut),
            "_figures": [_histogram(tokens)],
        }
        what = "document" if rag else "response"
        advice = []
        if rag:
            pieces = [chunks(int(t), settings.chunk_tokens, settings.chunk_overlap) for t in tokens]
            evidence["expected_chunks"] = int(sum(pieces))
            evidence["chunk_tokens"] = settings.chunk_tokens
            evidence["chunk_overlap"] = settings.chunk_overlap
            evidence["largest_document_chunks"] = int(max(pieces, default=0))
        if short_share > p["short_good"]:
            advice.append(
                f"Look at the {int(short.sum()):,} {what}s below "
                f"{evidence['short_below_tokens']} tokens. "
                + (
                    "A page that short is often a title page, a redirect or a failed extraction."
                    if rag
                    else "Remove them, or write a full answer."
                )
            )
        if long_share > p["long_good"]:
            advice.append(
                f"Split or shorten the {int(long.sum()):,} records above "
                f"{settings.max_tokens:,} tokens, or check that your model reads that many."
            )
        if cut_share > p["cut_good"]:
            advice.append(
                "Many texts stop without a full stop. Check whether the export cut them at a "
                "fixed length."
            )
        summary = (
            f"The middle record has {quantiles[3]:,.0f} tokens. {percent(short_share)} of the "
            f"{what}s are too short"
            + ("" if rag else f", {percent(long_share)} of the records are too long")
            + f" and {percent(cut_share)} stop mid-sentence."
        )
        if rag:
            summary += (
                f" In pieces of {settings.chunk_tokens} tokens the corpus makes about "
                f"{evidence['expected_chunks']:,} pieces."
            )
        return self.result(
            score=blend(parts), summary=summary, evidence=evidence, recommendations=advice
        )


def _histogram(tokens: npt.NDArray[np.int64]) -> dict[str, object]:
    """How many records have how many tokens, in bins that double."""
    top = max(int(tokens.max(initial=1)), 1)
    edges = [0, *(2**k for k in range(3, max(4, math.ceil(math.log2(top)) + 1)))]
    if edges[-1] < top:
        edges.append(top)
    counts, _ = np.histogram(tokens, bins=[*edges[:-1], edges[-1] + 1])
    labels = [f"{high:,}" for high in edges[1:]]
    return {
        "title": "Records by number of tokens",
        "kind": "bar",
        "data": {
            "x_label": "Tokens in a record, up to",
            "y_label": "Records",
            "series": [{"name": "Records", "x": labels, "y": [int(c) for c in counts]}],
        },
    }
