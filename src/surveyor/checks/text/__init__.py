"""Checks on corpora of text for fine-tuning and retrieval (SPEC-06 4.5)."""

from surveyor.checks.text import (
    contamination,
    diversity,
    duplicates,
    finetune_format,
    length,
    pii,
    queries,
    rag_corpus,
    validity,
)

__all__ = [
    "contamination",
    "diversity",
    "duplicates",
    "finetune_format",
    "length",
    "pii",
    "queries",
    "rag_corpus",
    "validity",
]
