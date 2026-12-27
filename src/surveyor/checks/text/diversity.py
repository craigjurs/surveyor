"""coverage.text_diversity: how many topics the corpus holds, and how evenly (SPEC-06 4.5.5)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import numpy.typing as npt
from scipy.cluster.hierarchy import fcluster, linkage
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from surveyor.checks._common import percent
from surveyor.checks.text._shared import TASKS, corpus_of, embedded
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.linalg import product
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.information.famd import effective_rank
from surveyor.text.embed import LsaEmbedder, unit_rows

SAMPLE = 20_000
MIN_RECORDS = 10
TERMS = 8
SHOWN_TOPICS = 12
MERGE_AT = 0.5


def merge_cells(centres: npt.NDArray[np.float64]) -> npt.NDArray[np.intp]:
    """Which topic each k-means cell belongs to, with topics numbered from 0.

    K-means cuts any cloud of points into cells of similar size, also a cloud that is one
    topic. Cells whose centres point the same way (average cosine similarity of at least
    ``MERGE_AT``) are therefore counted as one topic (proposal 0051).
    """
    if len(centres) < 2:
        return np.zeros(len(centres), dtype=np.intp)
    unit = unit_rows(centres)
    distance = np.clip(1.0 - product(unit, unit.T), 0.0, 2.0)
    tree = linkage(distance[np.triu_indices(len(unit), k=1)], method="average")
    found: npt.NDArray[np.intp] = fcluster(tree, t=1.0 - MERGE_AT, criterion="distance") - 1
    return found


def topic_count(n: int) -> int:
    """``round(sqrt(n / 2))``, kept between 5 and 50, and never more than the records allow."""
    return max(2, min(int(np.clip(round(math.sqrt(n / 2)), 5, 50)), n // 2))


@register_check
class TextDiversity(Check):
    id = "coverage.text_diversity"
    version = "1.0.0"
    investigate = ("text-topics",)
    category = "coverage"
    title = "Spread of the text over topics"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Places every record as a point by the words it uses, groups nearby points into "
        "topics, and measures how many topics there are and how evenly the records spread "
        "over them.",
        why="A model tuned on one topic answers everything in the voice of that topic. A "
        "search system can only find what somebody wrote down. Both are as broad as the "
        "corpus and no broader.",
        bad_means="Most of the corpus is about a few things. Outside them the product has "
        "little to go on.",
        analogy="A library with ten thousand books of which six thousand are cookbooks. It is "
        "large, and for most questions it is small.",
        learn_more=["topic-entropy", "embeddings", "lsa"],
    )
    config_defaults = {  # noqa: RUF012
        "entropy_good": 0.85,
        "entropy_bad": 0.50,
        "largest_good": 0.15,
        "largest_bad": 0.50,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        corpus = corpus_of(ctx)
        n = len(corpus)
        if n < MIN_RECORDS:
            return self.skip(f"needs at least {MIN_RECORDS} records to find topics")
        found = embedded(ctx)
        matrix = found.matrix
        rng = ctx.rng_for(self.id)
        rows = np.sort(rng.choice(n, size=SAMPLE, replace=False)) if n > SAMPLE else np.arange(n)
        sample = matrix[rows]
        cells = topic_count(n)
        model = KMeans(n_clusters=cells, n_init=5, random_state=ctx.config.seed).fit(sample)
        cell_of = model.labels_ if len(rows) == n else model.predict(matrix)
        merged = merge_cells(model.cluster_centers_)
        labels = merged[cell_of]
        k = int(merged.max()) + 1
        sizes = np.bincount(labels, minlength=k).astype(float)
        shares = sizes / sizes.sum()
        present = shares[shares > 0]
        topic_entropy = float(-(present * np.log(present)).sum() / math.log(k)) if k > 1 else 0.0
        largest = float(shares.max())
        centred = sample - sample.mean(axis=0)
        variances = np.einsum("ij,ij->j", centred, centred)  # the points are already rotated
        distances = np.sqrt(
            np.maximum(0.0, ((matrix - model.cluster_centers_[cell_of]) ** 2).sum(axis=1))
        )
        outliers = distances > np.percentile(distances, 99)
        order = np.argsort(-shares)
        terms = _top_terms(ctx, labels, k, ctx.config.privacy.min_label_count)
        topics = [
            {"topic": rank + 1, "share": float(shares[t]), "top_terms": terms.get(int(t), [])}
            for rank, t in enumerate(order[:SHOWN_TOPICS])
        ]
        advice = []
        if largest > p["largest_good"]:
            advice.append(
                f"The largest topic holds {percent(largest)} of the records. Decide whether "
                "the product is meant to be that narrow. If not, add text on the other topics "
                "or thin this one out."
            )
        if topic_entropy < p["entropy_good"]:
            advice.append(
                "Look at the top terms of each topic and write down which subjects are "
                "missing or thin. Pass the questions you expect with `queries` to test them."
            )
        return self.result(
            score=blend(
                [
                    (ramp(topic_entropy, good=p["entropy_good"], bad=p["entropy_bad"]), 0.6),
                    (ramp(largest, good=p["largest_good"], bad=p["largest_bad"]), 0.4),
                ]
            ),
            summary=(
                f"The records spread over {k} topics with an evenness of {topic_entropy:.2f} "
                f"(1 is perfectly even). The largest topic holds {percent(largest)} of them."
                if k > 1
                else "The records form a single topic: no part of the corpus stands apart "
                "from the rest."
            ),
            evidence={
                "n_records": n,
                "embedder": found.embedder.name,
                "n_topics": k,
                "n_cells": cells,
                "merge_at_cosine": MERGE_AT,
                "topic_entropy": topic_entropy,
                "largest_topic_share": largest,
                "effective_rank": effective_rank(variances),
                "dimensions": int(matrix.shape[1]),
                "n_outlier_records": int(outliers.sum()),
                "outlier_indexes": [int(i) for i in np.flatnonzero(outliers)[:20]],
                "topics": topics,
                **(
                    {"sampled": True, "sample_rows": len(rows), "total_rows": n}
                    if n > SAMPLE
                    else {}
                ),
                "_figures": [
                    {
                        "title": "Share of the records in each topic, largest first",
                        "kind": "bar",
                        "data": {
                            "x_label": "Topic",
                            "y_label": "Share of the records",
                            "series": [
                                {
                                    "name": "Share",
                                    "x": [str(i + 1) for i in range(k)],
                                    "y": [float(shares[t]) for t in order],
                                }
                            ],
                        },
                    }
                ],
            },
            recommendations=advice,
        )


def _top_terms(ctx: SurveyContext, labels: Any, k: int, min_records: int) -> dict[int, list[str]]:
    """The words that set each topic apart: the largest mean TF-IDF weights of its records.

    These are vocabulary and not sentences. A term has to be in at least ``min_records``
    records (and in 5), and one with a digit in it is left out, so that no number from a record
    is shown.
    """
    embedder = embedded(ctx).embedder
    texts = corpus_of(ctx).texts
    if isinstance(embedder, LsaEmbedder) and embedder.vectorizer is not None:
        vectorizer = embedder.vectorizer
        weights = embedder.weights(texts)
    else:
        try:
            vectorizer = TfidfVectorizer(sublinear_tf=True, min_df=2, max_features=50_000)
            weights = vectorizer.fit_transform(texts)
        except ValueError:
            return {}
    names = vectorizer.get_feature_names_out()
    in_records = np.asarray((weights > 0).sum(axis=0)).ravel()
    allowed = (in_records >= max(5, min_records)) & np.array(
        [not any(ch.isdigit() for ch in name) for name in names]
    )
    found: dict[int, list[str]] = {}
    overall = np.asarray(weights.mean(axis=0)).ravel()
    for topic in range(k):
        members = np.flatnonzero(labels == topic)
        if not len(members):
            continue
        lift = np.asarray(weights[members].mean(axis=0)).ravel() - overall
        lift[~allowed] = -np.inf
        best = np.argsort(-lift)[:TERMS]
        found[topic] = [str(names[i]) for i in best if np.isfinite(lift[i]) and lift[i] > 0]
    return found
