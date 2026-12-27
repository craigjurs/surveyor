"""What the text checks share: the corpus, its points and its near copies."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from surveyor.core import cache_keys
from surveyor.core.context import SurveyContext
from surveyor.core.task import TEXT_TASKS
from surveyor.text import minhash
from surveyor.text.embed import Embedder, Matrix, make_embedder
from surveyor.text.records import TextCorpus

TASKS = TEXT_TASKS
MINHASH_STREAM = "text.minhash"
"""The corpus and the evaluation set must draw the same 128 hash functions."""
EXAMPLES = 20
"""Record indexes that a check lists as examples."""


def corpus_of(ctx: SurveyContext) -> TextCorpus:
    if ctx.text_corpus is None:
        raise RuntimeError("this check needs a corpus of text")
    return ctx.text_corpus


@dataclass(frozen=True)
class Embedded:
    embedder: Embedder
    matrix: Matrix
    """One row of length 1 for each record."""


def embedded(ctx: SurveyContext) -> Embedded:
    """The records as points. Worked out once for a survey."""

    def build() -> Embedded:
        embedder = make_embedder(ctx.config.genai.embedder, ctx.config.seed)
        texts = corpus_of(ctx).texts
        embedder.fit(texts)
        return Embedded(embedder, embedder.embed(texts))

    return ctx.cache.get_or_compute(cache_keys.TEXT_EMBEDDINGS, build)


@dataclass(frozen=True)
class NearCopies:
    signatures: minhash.Signatures
    empty: npt.NDArray[np.bool_]
    """Records without any word."""
    clusters: minhash.Clusters
    exact_extra: npt.NDArray[np.bool_]
    """Records whose text, without case, spacing and punctuation, repeats an earlier record."""

    @property
    def near_extra(self) -> npt.NDArray[np.bool_]:
        """Near copies of an earlier record that are not exact copies of one."""
        out: npt.NDArray[np.bool_] = self.clusters.extra & ~self.exact_extra & ~self.empty
        return out


def near_copies(ctx: SurveyContext) -> NearCopies:
    def build() -> NearCopies:
        texts = corpus_of(ctx).texts
        sig, empty = minhash.signatures(texts, ctx.rng_for(MINHASH_STREAM))
        clusters = minhash.cluster(sig, empty, ctx.config.genai.near_dup_jaccard)
        seen: set[bytes] = set()
        exact = np.zeros(len(texts), dtype=bool)
        for i, text in enumerate(texts):
            if empty[i]:
                continue
            key = minhash.text_hash(text)
            exact[i] = key in seen
            seen.add(key)
        return NearCopies(sig, empty, clusters, exact)

    return ctx.cache.get_or_compute(cache_keys.TEXT_SIGNATURES, build)


def examples(flags: npt.NDArray[np.bool_]) -> list[int]:
    """The indexes of the first records with a flag."""
    return [int(i) for i in np.flatnonzero(flags)[:EXAMPLES]]
