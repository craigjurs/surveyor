"""One record of text, and the corpus that the text checks read (SPEC-06 4.1)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import numpy.typing as npt

Kind = Literal["text", "pair", "chat", "document"]

PLAIN = "plain"
"""A document of sentences: a text, Markdown, HTML, PDF, Word or PowerPoint file."""
STRUCTURED = "structured"
"""Code, configuration and sheets. They don't end in a full stop and may hold angle brackets."""


@dataclass(frozen=True)
class TextRecord:
    index: int
    kind: Kind
    text: str
    """What is embedded. A pair: the prompt, an empty line, the response. A chat: the messages,
    each after its role."""
    prompt: str | None = None
    response: str | None = None
    messages: tuple[dict[str, Any], ...] | None = None
    source: str | None = None
    """The file name of a document."""
    metadata: dict[str, Any] = field(default_factory=dict)
    pages: tuple[str, ...] | None = None
    """The text of each page of a PDF, slide of a deck or sheet of a workbook."""
    form: str = PLAIN
    html: bool = False
    """The text came out of an HTML file, so what is left of its tags is no surprise."""

    @property
    def answer(self) -> str:
        """The part a model learns to write: the response of a pair, the last assistant message
        of a chat, or the text itself."""
        if self.kind == "pair":
            return self.response or ""
        if self.kind == "chat":
            for message in reversed(self.messages or ()):
                if isinstance(message, dict) and message.get("role") == "assistant":
                    return str(message.get("content") or "")
            return ""
        return self.text


@dataclass(frozen=True)
class FileCounts:
    """What a folder held, and what of it was read (proposal 0050)."""

    found: int
    read: int
    not_read: dict[str, int]
    """Reason -> files: ``legacy_office``, ``protected``, ``damaged``, ``too_large``, ``image``,
    ``unknown_type``, ``missing_extra``."""
    cut_workbooks: int = 0
    """Workbooks of which only the first ``office_max_cells`` cells were read."""

    @property
    def unread_share(self) -> float:
        return (self.found - self.read) / self.found if self.found else 0.0


@dataclass
class TextCorpus:
    records: list[TextRecord]
    files: FileCounts | None = None
    queries: list[str] = field(default_factory=list)
    """Questions or tasks that the user expects (``coverage.text_queries``)."""
    topics: list[str] = field(default_factory=list)
    eval_records: list[TextRecord] | None = None
    """A second corpus that the model will be tested on (``text.contamination``)."""
    token_method: str = ""
    _tokens: npt.NDArray[np.int64] | None = None
    _answer_tokens: npt.NDArray[np.int64] | None = None

    def __len__(self) -> int:
        return len(self.records)

    @property
    def texts(self) -> list[str]:
        return [r.text for r in self.records]

    def kind_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for record in self.records:
            counts[record.kind] = counts.get(record.kind, 0) + 1
        return counts

    def tokens(self) -> npt.NDArray[np.int64]:
        """Tokens of every record."""
        if self._tokens is None:
            from surveyor.text.tokens import count_tokens

            self._tokens, self.token_method = count_tokens(self.texts)
        return self._tokens

    def answer_tokens(self) -> npt.NDArray[np.int64]:
        """Tokens of the part a model learns to write."""
        if self._answer_tokens is None:
            from surveyor.text.tokens import count_tokens

            self._answer_tokens, self.token_method = count_tokens([r.answer for r in self.records])
        return self._answer_tokens


def chat_text(messages: Sequence[Any]) -> str:
    """The messages of a chat as one text, each after its role."""
    parts = []
    for message in messages:
        if isinstance(message, dict):
            parts.append(f"{message.get('role', '')}: {message.get('content') or ''}")
    return "\n".join(parts)
