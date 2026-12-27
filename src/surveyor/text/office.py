"""The text of Word, PowerPoint and Excel files, read with the standard library (proposal 0050).

Each of these files is a zip archive of XML parts (ISO/IEC 29500). Only text is read. No macro,
formula or embedded object is run or opened, and no link is followed.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DC = "{http://purl.org/dc/elements/1.1/}"
DCTERMS = "{http://purl.org/dc/terms/}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

WORD = (".docx", ".docm")
SLIDES = (".pptx", ".pptm")
SHEETS = (".xlsx", ".xlsm")
LEGACY = (".doc", ".xls", ".ppt")
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
"""How a file in the old binary container starts. A file with a password is such a container,
whatever its extension."""
_NUMBER = re.compile(r"(\d+)\.xml$")


class OfficeError(Exception):
    """A file that was not read. ``reason`` is a key of ``FileCounts.not_read``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class OfficeText:
    text: str
    pages: tuple[str, ...] | None = None
    metadata: dict[str, str] = field(default_factory=dict)
    cut: bool = False
    """A workbook of which only the first cells were read."""


def read_office(path: Path, *, max_unpacked_mb: int = 200, max_cells: int = 200_000) -> OfficeText:
    """The text of one Office file. Raises ``OfficeError`` with the reason when it can't be read."""
    with path.open("rb") as handle:
        if handle.read(8) == _OLE:
            raise OfficeError("protected")
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise OfficeError("damaged") from None
    with archive:
        if sum(item.file_size for item in archive.infolist()) > max_unpacked_mb * 1024 * 1024:
            raise OfficeError("too_large")
        suffix = path.suffix.lower()
        try:
            if suffix in WORD:
                found = OfficeText(_word(archive))
            elif suffix in SLIDES:
                pages = _slides(archive)
                found = OfficeText("\n\n".join(p for p in pages if p), pages)
            else:
                pages, cut = _sheets(archive, max_cells)
                found = OfficeText("\n\n".join(p for p in pages if p), pages, cut=cut)
            found.metadata = _properties(archive)
        except OfficeError:
            raise
        except (KeyError, ElementTree.ParseError, zipfile.BadZipFile, ValueError, RuntimeError):
            # RuntimeError: a part of the archive is encrypted.
            raise OfficeError("damaged") from None
    return found


def _part(archive: zipfile.ZipFile, name: str) -> ElementTree.Element:
    data = archive.read(name)
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data[:4096]:
        # Office never writes one. A document type is how an XML file names things outside it.
        raise OfficeError("damaged")
    return ElementTree.fromstring(data)


def _names(archive: zipfile.ZipFile, prefix: str) -> list[str]:
    """The numbered parts under a prefix, such as ``ppt/slides/slide``, in number order."""
    found = []
    for name in archive.namelist():
        match = _NUMBER.search(name) if name.startswith(prefix) else None
        if match and "/" not in name[len(prefix) :]:
            found.append((int(match.group(1)), name))
    return [name for _, name in sorted(found)]


def _paragraph(node: ElementTree.Element, text_tag: str, tab: str, line_break: str) -> str:
    parts = []
    for child in node.iter():
        if child.tag == text_tag:
            parts.append(child.text or "")
        elif child.tag == tab:
            parts.append("\t")
        elif child.tag == line_break:
            parts.append("\n")
    return "".join(parts)


def _word(archive: zipfile.ZipFile) -> str:
    """Paragraphs, headings and table cells in reading order."""
    body = _part(archive, "word/document.xml").find(f"{W}body")
    lines: list[str] = []

    def walk(node: ElementTree.Element) -> None:
        for child in node:
            if child.tag == f"{W}p":
                lines.append(_paragraph(child, f"{W}t", f"{W}tab", f"{W}br"))
            elif child.tag == f"{W}tbl":
                for row in child.iter(f"{W}tr"):
                    cells = [
                        " ".join(
                            _paragraph(p, f"{W}t", f"{W}tab", f"{W}br") for p in cell.iter(f"{W}p")
                        ).strip()
                        for cell in row.findall(f"{W}tc")
                    ]
                    lines.append("\t".join(cells))
            elif child.tag != f"{W}sectPr":
                walk(child)  # content controls and other wrappers hold paragraphs too

    if body is not None:
        walk(body)
    return "\n".join(line for line in lines if line.strip())


def _slide_text(root: ElementTree.Element) -> str:
    lines = [_paragraph(p, f"{A}t", f"{A}tab", f"{A}br") for p in root.iter(f"{A}p")]
    return "\n".join(line for line in lines if line.strip())


def _slides(archive: zipfile.ZipFile) -> tuple[str, ...]:
    """The text of every slide in slide order, each followed by its speaker notes."""
    order = _slide_order(archive) or _names(archive, "ppt/slides/slide")
    pages = []
    for name in order:
        text = _slide_text(_part(archive, name))
        notes = _notes_of(archive, name)
        pages.append(f"{text}\n{notes}".strip() if notes else text)
    return tuple(pages)


def _relations(archive: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """Relation id -> (type, target path) of one part."""
    folder, _, name = part.rpartition("/")
    rels = f"{folder}/_rels/{name}.rels"
    if rels not in archive.namelist():
        return {}
    found = {}
    for rel in _part(archive, rels).iter(f"{PKG_REL}Relationship"):
        if rel.get("TargetMode") == "External":
            continue
        target = rel.get("Target", "")
        path = target.lstrip("/") if target.startswith("/") else _join(folder, target)
        found[rel.get("Id", "")] = (rel.get("Type", ""), path)
    return found


def _join(folder: str, target: str) -> str:
    parts = folder.split("/") if folder else []
    for piece in target.split("/"):
        if piece == "..":
            parts = parts[:-1]
        elif piece not in ("", "."):
            parts.append(piece)
    return "/".join(parts)


def _slide_order(archive: zipfile.ZipFile) -> list[str]:
    if "ppt/presentation.xml" not in archive.namelist():
        return []
    relations = _relations(archive, "ppt/presentation.xml")
    names = set(archive.namelist())
    order = []
    for slide in _part(archive, "ppt/presentation.xml").iter(
        "{http://schemas.openxmlformats.org/presentationml/2006/main}sldId"
    ):
        target = relations.get(slide.get(f"{REL}id", ""), ("", ""))[1]
        if target in names:
            order.append(target)
    return order


def _notes_of(archive: zipfile.ZipFile, slide: str) -> str:
    for kind, target in _relations(archive, slide).values():
        if kind.endswith("/notesSlide") and target in archive.namelist():
            lines = []
            root = _part(archive, target)
            for shape in root.iter(
                "{http://schemas.openxmlformats.org/presentationml/2006/main}sp"
            ):
                placeholder = shape.find(
                    ".//{http://schemas.openxmlformats.org/presentationml/2006/main}ph"
                )
                # The notes page repeats the slide image and the slide number as shapes.
                if placeholder is not None and placeholder.get("type") in ("sldImg", "sldNum"):
                    continue
                lines.append(_slide_text(shape))
            return "\n".join(line for line in lines if line.strip())
    return ""


def _sheets(archive: zipfile.ZipFile, max_cells: int) -> tuple[tuple[str, ...], bool]:
    """For each sheet its name, then every row as its cells joined by a tab."""
    names = set(archive.namelist())
    strings: list[str] = []
    if "xl/sharedStrings.xml" in names:
        for item in _part(archive, "xl/sharedStrings.xml").findall(f"{S}si"):
            strings.append("".join(t.text or "" for t in item.iter(f"{S}t")))
    relations = _relations(archive, "xl/workbook.xml")
    sheets = []
    for sheet in _part(archive, "xl/workbook.xml").iter(f"{S}sheet"):
        target = relations.get(sheet.get(f"{REL}id", ""), ("", ""))[1]
        if target in names:
            sheets.append((sheet.get("name", ""), target))
    pages, cells, cut = [], 0, False
    for title, target in sheets:
        lines = []
        with archive.open(target) as handle:
            if b"<!DOCTYPE" in handle.read(4096):
                raise OfficeError("damaged")
        with archive.open(target) as handle:
            row: list[str] = []
            for event, node in ElementTree.iterparse(handle, events=("start", "end")):
                if event == "start":
                    if node.tag == f"{S}row":
                        row = []
                    continue
                if node.tag == f"{S}c":
                    value = _cell(node, strings)
                    if value:
                        row.append(value)
                        cells += 1
                    node.clear()
                elif node.tag == f"{S}row":
                    if row:
                        lines.append("\t".join(row))
                    node.clear()
                    if cells >= max_cells:
                        cut = True
                        break
        pages.append("\n".join([title, *lines]) if lines else "")
        if cut:
            break
    return tuple(pages), cut


def _cell(node: ElementTree.Element, strings: list[str]) -> str:
    kind = node.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in node.iter(f"{S}t")).strip()
    value = node.findtext(f"{S}v")
    if value is None:
        return ""
    if kind == "s":
        position = int(value)
        return strings[position].strip() if 0 <= position < len(strings) else ""
    return value.strip()


def _properties(archive: zipfile.ZipFile) -> dict[str, str]:
    """The title and the date of the last change. The author is not read."""
    if "docProps/core.xml" not in archive.namelist():
        return {}
    root = _part(archive, "docProps/core.xml")
    found = {}
    title = (root.findtext(f"{DC}title") or "").strip()
    modified = (root.findtext(f"{DCTERMS}modified") or "").strip()
    if title:
        found["title"] = title
    if modified:
        found["modified"] = modified
    return found
