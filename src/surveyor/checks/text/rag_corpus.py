"""text.rag_corpus: is a set of documents in shape for retrieval? (SPEC-06 4.5.8)."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

import numpy as np
import pandas as pd

from surveyor.checks._common import percent
from surveyor.checks.text._shared import corpus_of, near_copies
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType

_DATE_KEY = re.compile(r"(?i)date|updated|modified|published")
BOILERPLATE_SHARE = 0.30
BOILERPLATE_MIN_CHARS = 20
BOILERPLATE_MIN_DOCUMENTS = 5
EMPTY_PAGE_CHARS = 50
SHOWN_LINES = 5
LINE_CHARS = 80


def _filled(value: Any) -> bool:
    return (
        value is not None
        and not (isinstance(value, float) and math.isnan(value))
        and bool(str(value).strip())
    )


@register_check
class RagCorpus(Check):
    id = "text.rag_corpus"
    version = "1.0.0"
    investigate = ("text-rag-corpus",)
    category = "text"
    title = "Shape of the documents for retrieval"
    applies_to = frozenset({TaskType.RAG})
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Checks what a retrieval system needs from its documents besides their words: a "
        "title, a source and a date for each, how many are out of date, how much of the text "
        "is a header or footer repeated on every page, and how many pages came out empty.",
        why="A search returns pieces of documents. Without a title and a date nobody can tell "
        "which piece to trust. Repeated footers make every piece look like every other. An "
        "empty page is a page that was a picture, and its content is not in the corpus at all.",
        bad_means="The documents need work before they are indexed: missing details, stale "
        "content, repeated boilerplate, or pages whose text was never extracted.",
        analogy="Moving an archive: boxes without labels, half of them holding the same cover "
        "letter, and some with only photographs of the pages inside.",
        learn_more=["rag-chunking"],
    )
    config_defaults = {  # noqa: RUF012
        "metadata_good": 0.1,
        "metadata_bad": 0.7,
        "stale_good": 0.1,
        "stale_bad": 0.6,
        "boilerplate_good": 0.05,
        "boilerplate_bad": 0.30,
        "empty_page_good": 0.02,
        "empty_page_bad": 0.30,
        "unread_good": 0.02,
        "unread_bad": 0.50,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        corpus = corpus_of(ctx)
        records = corpus.records
        n = len(records)
        evidence: dict[str, Any] = {"n_documents": n}
        parts: list[tuple[float, float]] = []
        advice: list[str] = []
        said: list[str] = []

        # A title, a source and a date for every document.
        dates: list[Any] = []
        complete = 0
        for record in records:
            stamp = next(
                (v for key, v in record.metadata.items() if _DATE_KEY.search(key) and _filled(v)),
                None,
            )
            dates.append(stamp)
            complete += bool(
                _filled(record.metadata.get("title"))
                and _filled(record.source)
                and stamp is not None
            )
        completeness = complete / n
        evidence["metadata_completeness"] = completeness
        parts.append((ramp(1 - completeness, good=p["metadata_good"], bad=p["metadata_bad"]), 0.25))
        said.append(f"{percent(completeness)} of the documents have a title, a source and a date")
        if 1 - completeness > p["metadata_good"]:
            advice.append(
                "Give every document a title, a source and a date. A search result without "
                "them can't be cited or judged for age."
            )

        # Age, measured from the newest document so that the result is the same on any day.
        parsed = pd.to_datetime(pd.Series(dates, dtype=object), errors="coerce", utc=True)
        dated = parsed.dropna()
        evidence["n_dated"] = len(dated)
        if len(dated):
            age = (dated.max() - dated).dt.days
            staleness = float((age > ctx.config.genai.stale_days).mean())
            evidence["staleness"] = staleness
            evidence["stale_days"] = ctx.config.genai.stale_days
            evidence["newest"] = dated.max().date().isoformat()
            evidence["oldest"] = dated.min().date().isoformat()
            parts.append((ramp(staleness, good=p["stale_good"], bad=p["stale_bad"]), 0.15))
            if staleness > p["stale_good"]:
                said.append(f"{percent(staleness)} of the dated ones are out of date")
                advice.append(
                    f"{percent(staleness)} of the dated documents are more than "
                    f"{ctx.config.genai.stale_days} days older than the newest. Remove the "
                    "ones that a newer document replaces."
                )

        # Lines that many documents share: headers, footers, legal notices.
        if n >= BOILERPLATE_MIN_DOCUMENTS:
            in_documents: Counter[str] = Counter()
            for record in records:
                lines = {line.strip() for line in record.text.splitlines()}
                in_documents.update(line for line in lines if len(line) >= BOILERPLATE_MIN_CHARS)
            needed = max(2, math.ceil(BOILERPLATE_SHARE * n))
            repeated = {line for line, seen in in_documents.items() if seen >= needed}
            total = sum(len(record.text) for record in records)
            taken = sum(
                len(line)
                for record in records
                for line in (raw.strip() for raw in record.text.splitlines())
                if line in repeated
            )
            boilerplate = taken / total if total else 0.0
            evidence["boilerplate_share"] = boilerplate
            evidence["n_boilerplate_lines"] = len(repeated)
            # R-06.5: these lines are templates and not content. The first 80 characters only.
            evidence["boilerplate_lines"] = [
                line[:LINE_CHARS]
                for line in sorted(repeated, key=lambda line: (-in_documents[line], line))[
                    :SHOWN_LINES
                ]
            ]
            parts.append(
                (ramp(boilerplate, good=p["boilerplate_good"], bad=p["boilerplate_bad"]), 0.30)
            )
            if boilerplate > p["boilerplate_good"]:
                said.append(f"{percent(boilerplate)} of the text is repeated headers or footers")
                advice.append(
                    "Strip the repeated lines listed in the evidence before indexing. They "
                    "make unrelated pieces look alike."
                )

        # Pages, slides and sheets without text.
        pages = [page for record in records if record.pages is not None for page in record.pages]
        if pages:
            lengths = np.array([len(page.strip()) for page in pages])
            empty_share = float((lengths < EMPTY_PAGE_CHARS).mean())
            evidence["empty_page_share"] = empty_share
            evidence["n_pages"] = len(pages)
            evidence["mean_characters_per_page"] = float(lengths.mean())
            parts.append(
                (ramp(empty_share, good=p["empty_page_good"], bad=p["empty_page_bad"]), 0.30)
            )
            if empty_share > p["empty_page_good"]:
                said.append(f"{percent(empty_share)} of the pages hold no text")
                advice.append(
                    "Pages, slides or sheets without text are usually pictures of text. Run "
                    "text recognition (OCR) on those files, or their content stays invisible."
                )

        copies = near_copies(ctx)
        groups = copies.clusters.groups()
        evidence["possible_versions"] = len(groups)
        evidence["documents_in_version_groups"] = int(sum(len(m) for m in groups.values()))
        if groups:
            advice.append(
                f"{len(groups):,} groups of documents are near copies of each other: possible "
                "versions of one document. `text.duplicates` lists them."
            )

        score = blend(parts)
        counts = corpus.files
        if counts is not None:
            evidence["files_found"] = counts.found
            evidence["files_read"] = counts.read
            evidence["files_not_read"] = dict(counts.not_read)
            evidence["unread_share"] = counts.unread_share
            evidence["workbooks_cut"] = counts.cut_workbooks
            # A verdict about a folder that was mostly not read is not a verdict about the
            # folder (proposal 0050).
            score *= ramp(counts.unread_share, good=p["unread_good"], bad=p["unread_bad"])
            if counts.unread_share > 0:
                reasons = ", ".join(
                    f"{k:,} {r.replace('_', ' ')}" for r, k in sorted(counts.not_read.items())
                )
                said.append(
                    f"{counts.found - counts.read:,} of {counts.found:,} files were not read "
                    f"({reasons})"
                )
            if counts.not_read.get("legacy_office"):
                advice.append(
                    "Save the old Office files (.doc, .xls, .ppt) in the current format "
                    "(.docx, .xlsx, .pptx) so that they can be read."
                )
            if counts.not_read.get("image"):
                advice.append("Image files are not read. Their text needs recognition (OCR) first.")
            if counts.not_read.get("missing_extra"):
                advice.append(
                    'PDF files need one more package: pip install "data-surveyor[genai]".'
                )
            if counts.not_read.get("protected"):
                advice.append("Remove the password from the protected files, or leave them out.")
        return self.result(
            score=score,
            summary="; ".join(said).capitalize() + ".",
            evidence=evidence,
            recommendations=advice,
        )
