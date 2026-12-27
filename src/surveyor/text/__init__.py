"""Text corpora for fine-tuning and retrieval (SPEC-06)."""

from __future__ import annotations

from typing import Any

from surveyor.text.records import TextCorpus, TextRecord

__all__ = ["TextCorpus", "TextRecord", "read_corpus"]


def read_corpus(
    data: Any,
    task: str = "rag",
    *,
    text: str | None = None,
    prompt: str | None = None,
    response: str | None = None,
    config: Any = None,
) -> TextCorpus:
    """The records of ``data`` as a survey reads them, to look into a finding of a text check.

    ``data`` is what ``survey()`` takes for the tasks ``finetune`` and ``rag``: a folder of
    documents, a file of records, a DataFrame or a list. The index of a record is the record
    index that a report names. Nothing is sent anywhere.
    """
    from surveyor.config import load_config
    from surveyor.core.task import TaskSpec
    from surveyor.text.loaders import load_corpus

    spec = TaskSpec(type=task, text=text, prompt=prompt, response=response)  # type: ignore[arg-type]
    return load_corpus(data, spec, load_config(config)).corpus
