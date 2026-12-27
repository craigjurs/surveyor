"""Small Word, PowerPoint and Excel files for tests, written with the standard library.

Each file holds the parts that Surveyor reads and the parts that Office needs to recognise the
file, and nothing else. They are made for tests of the readers, not for people to open.
"""

from __future__ import annotations

import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from xml.sax.saxutils import escape

_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _relations(targets: Sequence[tuple[str, str, str]]) -> str:
    rows = "".join(
        f'<Relationship Id="{key}" Type="{_OFFICE}/relationships/{kind}" Target="{target}"/>'
        for key, kind, target in targets
    )
    return f'{_HEAD}<Relationships xmlns="{_PACKAGE}/relationships">{rows}</Relationships>'


def _core(title: str | None, modified: str | None) -> str:
    parts = ""
    if title:
        parts += f"<dc:title>{escape(title)}</dc:title>"
    if modified:
        parts += f'<dcterms:modified xsi:type="dcterms:W3CDTF">{modified}</dcterms:modified>'
    return (
        f'{_HEAD}<cp:coreProperties xmlns:cp="{_PACKAGE}/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">{parts}</cp:coreProperties>'
    )


def _write(path: Path, parts: Mapping[str, str], title: str | None, modified: str | None) -> Path:
    path = Path(path)
    types = "".join(
        f'<Override PartName="/{name}" ContentType="application/xml"/>' for name in parts
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            f'{_HEAD}<Types xmlns="{_PACKAGE}/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            f'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            f"{types}</Types>",
        )
        for name, body in parts.items():
            archive.writestr(name, body)
        if title or modified:
            archive.writestr("docProps/core.xml", _core(title, modified))
    return path


def write_docx(
    path: Path,
    paragraphs: Sequence[str],
    *,
    table: Sequence[Sequence[str]] = (),
    title: str | None = None,
    modified: str | None = None,
) -> Path:
    """A Word file with these paragraphs and, after them, one table."""

    def paragraph(text: str) -> str:
        return f'<w:p><w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'

    rows = "".join(
        "<w:tr>" + "".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row) + "</w:tr>"
        for row in table
    )
    body = "".join(paragraph(text) for text in paragraphs) + (
        f"<w:tbl>{rows}</w:tbl>" if rows else ""
    )
    document = f'{_HEAD}<w:document xmlns:w="{_W}"><w:body>{body}</w:body></w:document>'
    return _write(
        path,
        {
            "_rels/.rels": _relations([("rId1", "officeDocument", "word/document.xml")]),
            "word/document.xml": document,
        },
        title,
        modified,
    )


def write_pptx(
    path: Path,
    slides: Sequence[str],
    *,
    notes: Mapping[int, str] | None = None,
    title: str | None = None,
    modified: str | None = None,
) -> Path:
    """A PowerPoint file with one text box on each slide. ``notes`` maps the number of a
    slide, from 0, to its speaker notes. A slide with empty text has no text box: a slide that
    is a picture."""
    notes = notes or {}

    def shape(text: str, placeholder: str = "body") -> str:
        lines = "".join(
            f"<a:p><a:r><a:t>{escape(line)}</a:t></a:r></a:p>" for line in text.split("\n")
        )
        return (
            f'<p:sp><p:nvSpPr><p:nvPr><p:ph type="{placeholder}"/></p:nvPr></p:nvSpPr>'
            f"<p:txBody>{lines}</p:txBody></p:sp>"
        )

    def page(root: str, shapes: str) -> str:
        return (
            f'{_HEAD}<p:{root} xmlns:p="{_P}" xmlns:a="{_A}"><p:cSld><p:spTree>{shapes}'
            f"</p:spTree></p:cSld></p:{root}>"
        )

    parts = {"_rels/.rels": _relations([("rId1", "officeDocument", "ppt/presentation.xml")])}
    ids, relations = "", []
    for i, text in enumerate(slides, start=1):
        ids += f'<p:sldId id="{255 + i}" r:id="rId{i}"/>'
        relations.append((f"rId{i}", "slide", f"slides/slide{i}.xml"))
        parts[f"ppt/slides/slide{i}.xml"] = page("sld", shape(text) if text else "")
        if i - 1 in notes:
            parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = _relations(
                [("rId1", "notesSlide", f"../notesSlides/notesSlide{i}.xml")]
            )
            parts[f"ppt/notesSlides/notesSlide{i}.xml"] = page(
                "notes", shape(str(i), "sldNum") + shape(notes[i - 1])
            )
    parts["ppt/presentation.xml"] = (
        f'{_HEAD}<p:presentation xmlns:p="{_P}" xmlns:r="{_OFFICE}/relationships">'
        f"<p:sldIdLst>{ids}</p:sldIdLst></p:presentation>"
    )
    parts["ppt/_rels/presentation.xml.rels"] = _relations(relations)
    return _write(path, parts, title, modified)


def write_xlsx(
    path: Path,
    sheets: Mapping[str, Sequence[Sequence[object]]],
    *,
    title: str | None = None,
    modified: str | None = None,
) -> Path:
    """An Excel file with these sheets, each a list of rows. Text is stored the way Excel
    stores it, in one shared list."""
    strings: list[str] = []
    places: dict[str, int] = {}
    parts = {"_rels/.rels": _relations([("rId1", "officeDocument", "xl/workbook.xml")])}
    listed, relations = "", []
    for i, (name, rows) in enumerate(sheets.items(), start=1):
        body = ""
        for row in rows:
            cells = ""
            for value in row:
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    cells += f"<c><v>{value}</v></c>"
                else:
                    text = str(value)
                    if text not in places:
                        places[text] = len(strings)
                        strings.append(text)
                    cells += f'<c t="s"><v>{places[text]}</v></c>'
            body += f"<row>{cells}</row>"
        parts[f"xl/worksheets/sheet{i}.xml"] = (
            f'{_HEAD}<worksheet xmlns="{_S}"><sheetData>{body}</sheetData></worksheet>'
        )
        listed += f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        relations.append((f"rId{i}", "worksheet", f"worksheets/sheet{i}.xml"))
    parts["xl/workbook.xml"] = (
        f'{_HEAD}<workbook xmlns="{_S}" xmlns:r="{_OFFICE}/relationships">'
        f"<sheets>{listed}</sheets></workbook>"
    )
    parts["xl/_rels/workbook.xml.rels"] = _relations(relations)
    shared = "".join(f"<si><t>{escape(text)}</t></si>" for text in strings)
    parts["xl/sharedStrings.xml"] = f'{_HEAD}<sst xmlns="{_S}">{shared}</sst>'
    return _write(path, parts, title, modified)
