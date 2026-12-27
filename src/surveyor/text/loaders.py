"""Loading text: tables of records, and folders of documents (SPEC-06 4.1, proposal 0050)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pandas as pd

from surveyor.config import GenaiConfig, SurveyConfig
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.task import TaskSpec
from surveyor.io import files
from surveyor.io.sources import SourceInfo, resolve, scheme_of, spark
from surveyor.text import office
from surveyor.text.records import (
    PLAIN,
    STRUCTURED,
    FileCounts,
    TextCorpus,
    TextRecord,
    chat_text,
)

PROMPT_NAMES = ("prompt", "instruction", "input", "question")
RESPONSE_NAMES = ("response", "output", "completion", "answer")
TEXT_NAMES = ("text", "content", "body", "document")
CONTEXT_NAMES = ("context", "input")
"""A passage that belongs to the prompt, as in "instruction" with "context" or "input"."""
MESSAGES = "messages"

TABLES = (".jsonl", ".json", ".csv", ".tsv", ".parquet")
"""A single file with one of these extensions holds records. Any other single file is one
document."""
PLAIN_TEXT = (".txt", ".md", ".rst", ".log")
HTML = (".html", ".htm")
PDF = (".pdf",)
CODE = (".py", ".sql", ".r", ".scala", ".java", ".js", ".ts", ".sh")
NOTEBOOK = (".ipynb",)
CONFIGURATION = (".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".xml", ".csv", ".tsv")
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg", ".heic")
READABLE = (
    *PLAIN_TEXT,
    *HTML,
    *PDF,
    *office.WORD,
    *office.SLIDES,
    *office.SHEETS,
    *CODE,
    *NOTEBOOK,
    *CONFIGURATION,
)
"""What is read from a folder unless ``[genai] extensions`` says otherwise."""

_HEADING = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)
_PDF_DATE = re.compile(r"D:(\d{4})(\d{2})?(\d{2})?")


@dataclass(frozen=True)
class LoadedCorpus:
    corpus: TextCorpus
    frame: pd.DataFrame
    """One row for each record: its kind, its source, and the other fields of the record."""
    info: SourceInfo
    hashes: pd.DataFrame
    """Kind and a hash of the text of each record: what the fingerprint of the dataset is of."""


def load_corpus(
    data: Any,
    task: TaskSpec,
    config: SurveyConfig,
    *,
    queries: Any = None,
    topics: Any = None,
    eval_data: Any = None,
) -> LoadedCorpus:
    """Whatever ``data`` points at as a corpus: a folder of documents, a file of records, one
    document, a DataFrame, or a list of texts or of records."""
    records, counts, info = _records(data, task, config)
    if not records:
        raise InputError(
            "No text was found in the data.",
            code=ErrorCode.INPUT_UNREADABLE,
            hint="Point at a folder with documents or at a file with a text field."
            + (f" Of {counts.found:,} files none could be read." if counts else ""),
            details={"files_not_read": dict(counts.not_read)} if counts else {},
        )
    corpus = TextCorpus(
        records,
        files=counts,
        queries=read_lines(queries, "queries"),
        topics=read_lines(topics, "topics"),
        eval_records=None if eval_data is None else _records(eval_data, task, config)[0],
    )
    return LoadedCorpus(corpus, _frame(records), info, _hashes(records))


def read_lines(source: Any, what: str) -> list[str]:
    """Questions or topics: a list, or a file with one on each line (or a JSON list)."""
    if source is None:
        return []
    if isinstance(source, (str, os.PathLike)):
        path = Path(source)
        if not path.is_file():
            raise InputError(
                f"The file with {what} was not found: {path.name}",
                code=ErrorCode.INPUT_NOT_FOUND,
                hint="Check the path, or pass a list.",
            )
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if path.suffix.lower() == ".json":
            try:
                source = json.loads(text)
            except ValueError:
                raise InputError(
                    f"Could not read {path.name} as a JSON list.",
                    code=ErrorCode.INPUT_UNREADABLE,
                    hint=f'Write the {what} as a list, such as ["first", "second"].',
                ) from None
        else:
            source = text.splitlines()
    if isinstance(source, (str, bytes, Mapping)) or not isinstance(source, Sequence):
        raise InputError(
            f"The {what} are not a list.",
            code=ErrorCode.INPUT_UNREADABLE,
            hint=f"Pass a list of texts, or a file with one of the {what} on each line.",
        )
    return [line for line in (str(item).strip() for item in source) if line]


def _records(
    data: Any, task: TaskSpec, config: SurveyConfig
) -> tuple[list[TextRecord], FileCounts | None, SourceInfo]:
    if isinstance(data, pd.DataFrame):
        records = records_from_frame(data, task)
        return records, None, SourceInfo(total_rows=len(records), loaded_rows=len(records))
    if isinstance(data, (list, tuple)):
        frame = (
            pd.DataFrame({"text": list(data)})
            if all(isinstance(item, str) for item in data)
            else pd.DataFrame(list(data))
        )
        return _records(frame, task, config)
    if scheme_of(data) is not None or spark.is_spark_frame(data):
        frame, table = resolve(data, task=task, config=config)
        return records_from_frame(frame, task), None, table
    if not isinstance(data, (str, os.PathLike)):
        raise InputError(
            f"Surveyor cannot read text from a {type(data).__name__}.",
            code=ErrorCode.UNSUPPORTED_FORMAT,
            hint="Pass a folder, a file, a pandas DataFrame, or a list of texts or of records.",
        )
    path = Path(data)
    if not path.exists():
        raise InputError(
            f"Not found: {path}",
            code=ErrorCode.INPUT_NOT_FOUND,
            hint="Check the path and try again.",
        )
    if path.is_file() and path.suffix.lower() in TABLES:
        read = files.read(path, na_values=[""], thousands=None)
        records = records_from_frame(read.frame, task)
        info = SourceInfo(
            source_ref=path.name,
            loader=read.loader,
            encoding=read.encoding,
            total_rows=len(records),
            loaded_rows=len(records),
            warnings=read.warnings,
        )
        return records, None, info
    found = [path] if path.is_file() else _walk(path)
    root = path.parent if path.is_file() else path
    records, counts = read_documents(found, root, config.genai)
    info = SourceInfo(
        source_ref=path.name,
        loader="document" if path.is_file() else "folder",
        total_rows=len(records),
        loaded_rows=len(records),
        warnings=_folder_warnings(counts),
    )
    return records, counts, info


def _folder_warnings(counts: FileCounts) -> list[str]:
    if counts.found == counts.read:
        return []
    reasons = ", ".join(f"{n:,} {reason}" for reason, n in sorted(counts.not_read.items()))
    return [
        f"{counts.found - counts.read:,} of {counts.found:,} files were not read ({reasons}). "
        "The report describes the files that were read."
    ]


def _walk(folder: Path) -> list[Path]:
    """Every file under a folder, in the order of their paths. Hidden files and folders (a name
    that starts with a dot) are left out and not counted."""
    found = []
    for path in folder.rglob("*"):
        relative = path.relative_to(folder)
        if path.is_file() and not any(part.startswith(".") for part in relative.parts):
            found.append(path)
    return sorted(found, key=lambda p: p.relative_to(folder).as_posix())


# --- records from a table -----------------------------------------------------------------


def _find(columns: Sequence[str], names: Sequence[str]) -> str | None:
    lowered = {str(c).lower(): str(c) for c in reversed(columns)}
    return next((lowered[n] for n in names if n in lowered), None)


def _named(frame: pd.DataFrame, name: str, role: str) -> str:
    if name not in frame.columns:
        raise InputError(
            f"The {role} field {name!r} is not in the data.",
            code=ErrorCode.COLUMN_NOT_FOUND,
            hint="Use one of the field names in details.columns.",
            details={"columns": [str(c) for c in frame.columns]},
        )
    return name


def _text(value: Any) -> str | None:
    """A cell as text. None for a missing one."""
    if value is None or (isinstance(value, float) and value != value) or value is pd.NA:
        return None
    return value if isinstance(value, str) else str(value)


def _messages(value: Any) -> tuple[dict[str, Any], ...] | None:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if hasattr(value, "tolist"):
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        return None
    return tuple(dict(m) if isinstance(m, Mapping) else {"role": "", "content": m} for m in value)


def _plain(value: Any) -> Any:
    """A metadata value that a table can hold."""
    if isinstance(value, (list, tuple, dict, set)) or hasattr(value, "tolist"):
        return json.dumps(value.tolist() if hasattr(value, "tolist") else value, default=str)
    return value


def records_from_frame(frame: pd.DataFrame, task: TaskSpec) -> list[TextRecord]:
    """One record for each row: a chat, a pair of prompt and response, or a text."""
    frame = frame.rename(columns=str)
    columns = [str(c) for c in frame.columns]
    text_columns = [task.text] if isinstance(task.text, str) else list(task.text or [])
    prompt = _named(frame, task.prompt, "prompt") if task.prompt else None
    response = _named(frame, task.response, "response") if task.response else None
    for name in text_columns:
        _named(frame, name, "text")
    chat = context = None
    if not text_columns and not prompt and not response:
        chat = _find(columns, (MESSAGES,))
        if chat is None:
            prompt, response = _find(columns, PROMPT_NAMES), _find(columns, RESPONSE_NAMES)
            if prompt is not None and response is not None:
                context = _find([c for c in columns if c != prompt], CONTEXT_NAMES)
            if prompt is None or response is None:
                prompt = response = None
                found = _find(columns, TEXT_NAMES)
                if found is None:
                    raise InputError(
                        "No text field was found in the data.",
                        code=ErrorCode.COLUMN_NOT_FOUND,
                        hint="Name it with text=... in Python or --text-field on the command "
                        "line, or the two fields of a pair with prompt=... and response=....",
                        details={"columns": columns},
                    )
                text_columns = [found]
    elif (prompt is None) != (response is None):
        raise InputError(
            "A pair needs both a prompt field and a response field.",
            code=ErrorCode.INVALID_TASK,
            hint="Name the other field too, or name a text field instead.",
        )
    used = {*text_columns, prompt, response, chat, context}
    rest = [c for c in columns if c not in used]
    source = "source" if "source" in rest else None
    records = []
    for index, row in enumerate(frame.to_dict("records")):
        metadata = {name: _plain(row[name]) for name in rest if name != source}
        origin = _text(row[source]) if source else None
        if chat is not None:
            messages = _messages(row[chat])
            text = chat_text(messages or ())
            records.append(
                TextRecord(index, "chat", text, messages=messages, source=origin, metadata=metadata)
            )
        elif prompt is not None and response is not None:
            asked, answered = _text(row[prompt]), _text(row[response])
            passage = _text(row[context]) if context else None
            if asked and passage:
                asked = f"{asked}\n\n{passage}"
            text = f"{asked or ''}\n\n{answered or ''}".strip("\n")
            records.append(
                TextRecord(index, "pair", text, asked, answered, source=origin, metadata=metadata)
            )
        else:
            parts = [_text(row[name]) or "" for name in text_columns]
            records.append(
                TextRecord(index, "text", "\n\n".join(parts), source=origin, metadata=metadata)
            )
    return records


# --- documents from files -----------------------------------------------------------------


class _Stripper(HTMLParser):
    """The text of an HTML page without its tags, scripts and styles."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title.append(data)
        elif not self._skip:
            self.parts.append(data)


def strip_html(page: str) -> tuple[str, str]:
    """The text and the title of an HTML page."""
    parser = _Stripper()
    parser.feed(page)
    parser.close()
    lines = (line.strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line), " ".join("".join(parser.title).split())


def _decode(data: bytes) -> str:
    """Bytes as text. Bytes that are not UTF-8 become the replacement character, which
    ``text.validity`` counts."""
    if b"\x00" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise office.OfficeError("damaged")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def _notebook(text: str) -> str:
    """The source of the cells of a notebook. Outputs are left out."""
    try:
        cells = json.loads(text).get("cells", [])
    except (ValueError, AttributeError):
        raise office.OfficeError("damaged") from None
    parts = []
    for cell in cells:
        source = cell.get("source", "") if isinstance(cell, dict) else ""
        parts.append("".join(source) if isinstance(source, list) else str(source))
    return "\n\n".join(part for part in parts if part.strip())


def _pdf(path: Path) -> tuple[tuple[str, ...], dict[str, str]]:
    if find_spec("pypdf") is None:
        raise office.OfficeError("missing_extra")
    import pypdf

    try:
        reader = pypdf.PdfReader(str(path))
        if reader.is_encrypted:
            raise office.OfficeError("protected")
        pages = tuple((page.extract_text() or "").strip() for page in reader.pages)
        details = reader.metadata
        title = str(details.title or "").strip() if details else ""
        stamp = (
            str(details.get("/ModDate") or details.get("/CreationDate") or "") if details else ""
        )
    except office.OfficeError:
        raise
    except Exception:  # pypdf raises many kinds of error on a damaged file
        raise office.OfficeError("damaged") from None
    metadata = {"title": title} if title else {}
    match = _PDF_DATE.search(stamp)
    if match:
        metadata["modified"] = f"{match.group(1)}-{match.group(2) or '01'}-{match.group(3) or '01'}"
    return pages, metadata


def read_documents(
    paths: Sequence[Path], root: Path, config: GenaiConfig
) -> tuple[list[TextRecord], FileCounts]:
    """One record for each file that can be read, and a count of the others by reason."""
    wanted = {e.lower() for e in config.extensions} or set(READABLE)
    extra = {e.lower() for e in config.extra_text_extensions}
    limit = config.office_max_unpacked_mb * 1024 * 1024
    records: list[TextRecord] = []
    not_read: dict[str, int] = {}
    cut = 0
    for path in paths:
        suffix = path.suffix.lower()
        try:
            if suffix in office.LEGACY:
                raise office.OfficeError("legacy_office")
            if suffix in IMAGES:
                raise office.OfficeError("image")
            if suffix not in wanted | extra:
                raise office.OfficeError("unknown_type")
            if path.stat().st_size > limit:
                raise office.OfficeError("too_large")
            pages: tuple[str, ...] | None = None
            metadata: dict[str, str] = {}
            form, from_html = PLAIN, False
            if suffix in (*office.WORD, *office.SLIDES, *office.SHEETS):
                found = office.read_office(
                    path,
                    max_unpacked_mb=config.office_max_unpacked_mb,
                    max_cells=config.office_max_cells,
                )
                text, pages, metadata = found.text, found.pages, found.metadata
                cut += found.cut
                if suffix in (*office.SHEETS, *office.SLIDES):
                    form = STRUCTURED  # cells and bullet points end without a full stop
            elif suffix in PDF:
                pages, metadata = _pdf(path)
                text = "\n\n".join(page for page in pages if page)
            else:
                text = _decode(path.read_bytes())
                if suffix in HTML:
                    text, title = strip_html(text)
                    from_html = True
                    metadata = {"title": title} if title else {}
                elif suffix in NOTEBOOK:
                    text, form = _notebook(text), STRUCTURED
                elif suffix in (*CODE, *CONFIGURATION):
                    form = STRUCTURED
                elif suffix == ".md":
                    heading = _HEADING.search(text)
                    metadata = {"title": heading.group(1)} if heading else {}
        except office.OfficeError as problem:
            not_read[problem.reason] = not_read.get(problem.reason, 0) + 1
            continue
        except OSError:
            not_read["damaged"] = not_read.get("damaged", 0) + 1
            continue
        records.append(
            TextRecord(
                index=len(records),
                kind="document",
                text=text,
                source=path.relative_to(root).as_posix(),
                metadata={**metadata, "type": suffix.lstrip(".")},
                pages=pages,
                form=form,
                html=from_html,
            )
        )
    return records, FileCounts(len(paths), len(records), not_read, cut)


# --- the table of records -----------------------------------------------------------------


def _frame(records: Sequence[TextRecord]) -> pd.DataFrame:
    """One row for each record with its kind, its source and its other fields. No text."""
    names: list[str] = []
    for record in records:
        names.extend(name for name in record.metadata if name not in names)
    columns: dict[str, list[Any]] = {
        "kind": [r.kind for r in records],
        "source": [r.source for r in records],
    }
    for name in names:
        key = name if name not in columns else f"{name}_field"
        columns[key] = [r.metadata.get(name) for r in records]
    return pd.DataFrame(columns)


def _hashes(records: Sequence[TextRecord]) -> pd.DataFrame:
    digests = [
        hashlib.blake2b(r.text.encode("utf-8", "replace"), digest_size=16).hexdigest()
        for r in records
    ]
    return pd.DataFrame({"kind": [r.kind for r in records], "text_hash": digests})
