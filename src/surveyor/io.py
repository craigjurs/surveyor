"""Loading tabular files (SPEC-01 4.1)."""

from __future__ import annotations

import csv
import io
import json
import warnings
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import pandas as pd

from surveyor.config import DEFAULT_NA_VALUES
from surveyor.core.errors import ErrorCode, InputError

SUPPORTED = (".csv", ".tsv", ".txt", ".parquet", ".xlsx", ".json", ".jsonl")
SNIFF_BYTES = 64 * 1024
ENCODINGS = ("utf-8", "utf-8-sig", "latin-1")
_DELIMITERS = ",;\t|"


@dataclass(frozen=True)
class LoadedData:
    frame: pd.DataFrame
    loader: str
    """``dataframe``, or the file kind: ``csv``, ``parquet``, ``excel``, ``json`` or ``jsonl``."""
    encoding: str | None = None
    """Text files only."""
    warnings: list[str] = field(default_factory=list)


def load(
    path: str | Path | pd.DataFrame,
    *,
    sep: str | None = None,
    encoding: str | None = None,
    sheet: str | int | None = None,
    na_values: Sequence[str] = DEFAULT_NA_VALUES,
    thousands: str | None = None,
) -> pd.DataFrame:
    """Read a file into a DataFrame. A DataFrame passes through unchanged.

    ``sep`` and ``encoding`` replace detection for text files, and ``sheet`` picks an Excel sheet.
    """
    return read(
        path, sep=sep, encoding=encoding, sheet=sheet, na_values=na_values, thousands=thousands
    ).frame


def read(
    path: str | Path | pd.DataFrame,
    *,
    sep: str | None = None,
    encoding: str | None = None,
    sheet: str | int | None = None,
    na_values: Sequence[str] = DEFAULT_NA_VALUES,
    thousands: str | None = None,
) -> LoadedData:
    """``load()`` that also says how the file was read."""
    if isinstance(path, pd.DataFrame):
        return LoadedData(path, "dataframe")
    path = Path(path)
    if not path.exists():
        raise InputError(
            f"File not found: {path}",
            code=ErrorCode.INPUT_NOT_FOUND,
            hint="Check the path and try again.",
        )
    suffix = path.suffix.lower()
    if path.is_dir() or suffix not in SUPPORTED:
        kind = "a folder" if path.is_dir() else f"{path.suffix or 'a file with no extension'!r}"
        raise InputError(
            f"Surveyor cannot read {kind}.",
            code=ErrorCode.UNSUPPORTED_FORMAT,
            hint=f"Convert the data to one of: {', '.join(SUPPORTED)}.",
            details={"supported": list(SUPPORTED)},
        )
    options: dict[str, Any] = {"na_values": list(na_values), "keep_default_na": False}
    if thousands:
        options["thousands"] = thousands
    try:
        if suffix == ".parquet":
            return _read_parquet(path)
        if suffix == ".xlsx":
            return _read_excel(path, sheet, options)
        if suffix in (".json", ".jsonl"):
            return _read_json(path, encoding, lines=suffix == ".jsonl")
        return _read_text(path, sep, encoding, options)
    except InputError:
        raise
    except Exception as exc:
        # Parser messages can quote the file, so only the type is passed on.
        raise InputError(
            f"Could not read {path.name} as {suffix[1:]} ({type(exc).__name__}).",
            code=ErrorCode.INPUT_UNREADABLE,
            hint=_HINTS.get(suffix, _TEXT_HINT),
        ) from None


_TEXT_HINT = (
    "Check that the file is text with a header row and the same number of fields on every line."
)
_HINTS = {
    ".parquet": "Check that the file is a complete Parquet file.",
    ".xlsx": "Check that the file opens in a spreadsheet program and that the sheet exists.",
    ".json": 'Use a JSON list of records, such as [{"a": 1}, {"a": 2}].',
    ".jsonl": 'Put one JSON record on each line, such as {"a": 1}.',
}


def unique_names(names: Iterable[object]) -> tuple[list[str], list[str]]:
    """Text column names without repeats (R-01.3), and a warning for each name that repeated."""
    wanted = [str(name) for name in names]
    taken = set(wanted)
    seen: dict[str, int] = {}
    out = []
    for name in wanted:
        seen[name] = seen.get(name, 0) + 1
        if seen[name] == 1:
            out.append(name)
            continue
        new = f"{name}__{seen[name]}"
        while new in taken:
            seen[name] += 1
            new = f"{name}__{seen[name]}"
        taken.add(new)
        out.append(new)
    return out, [
        f"Column name {name!r} appears more than once; the repeats were renamed with a suffix."
        for name, count in Counter(wanted).items()
        if count > 1
    ]


def _read_parquet(path: Path) -> LoadedData:
    _need("pyarrow", path)
    frame = pd.read_parquet(path, engine="pyarrow")
    if any(name is not None for name in frame.index.names):
        frame = frame.reset_index()  # a named index is data, and checks only look at columns
    return LoadedData(frame, "parquet")


def _read_excel(path: Path, sheet: str | int | None, options: dict[str, Any]) -> LoadedData:
    _need("openpyxl", path)
    place = 0 if sheet is None else sheet

    def parse(**extra: Any) -> pd.DataFrame:
        frame: pd.DataFrame = pd.read_excel(path, sheet_name=place, engine="openpyxl", **extra)
        return frame

    frame = _parse_with_markers(parse, options)
    frame, notes = _restore_names(frame, parse)
    return LoadedData(frame, "excel", warnings=notes)


def _read_json(path: Path, encoding: str | None, *, lines: bool) -> LoadedData:
    text, used, notes = _decode(path, encoding)
    # pandas would turn "007" into 7 and guess dates from column names, so parse here instead.
    records = (
        [json.loads(line) for line in text.split("\n") if line.strip()]
        if lines
        else json.loads(text)
    )
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError("not a list of records")
    return LoadedData(pd.DataFrame(records), "jsonl" if lines else "json", used, notes)


def _decode(path: Path, encoding: str | None) -> tuple[str, str, list[str]]:
    raw = path.read_bytes()
    for candidate in [encoding] if encoding else _encodings(raw[:SNIFF_BYTES]):
        try:
            return raw.decode(candidate), candidate, _encoding_note(candidate, encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("no encoding fits")


def _encodings(head: bytes) -> Sequence[str]:
    if b"\0" in head:
        raise ValueError("binary or UTF-16 content")
    # A byte order mark also decodes as plain UTF-8, so look for it to record the right name.
    return ENCODINGS[1:] if head.startswith(b"\xef\xbb\xbf") else ENCODINGS


def _encoding_note(used: str, asked: str | None) -> list[str]:
    if used == "latin-1" and asked is None:
        return ["The file is not valid UTF-8, so it was read as latin-1; check accented letters."]
    return []


def _read_text(
    path: Path, sep: str | None, encoding: str | None, options: dict[str, Any]
) -> LoadedData:
    with path.open("rb") as handle:
        head = handle.read(SNIFF_BYTES)
    candidates = [encoding] if encoding else _encodings(head)
    for candidate in candidates:
        try:
            frame, notes = _read_delimited(path, head, sep, candidate, options)
        except UnicodeDecodeError:
            continue
        return LoadedData(frame, "csv", candidate, _encoding_note(candidate, encoding) + notes)
    raise ValueError("no encoding fits")


def _read_delimited(
    path: Path, head: bytes, sep: str | None, encoding: str, options: dict[str, Any]
) -> tuple[pd.DataFrame, list[str]]:
    delimiter = sep or _delimiter(path.suffix.lower(), head.decode(encoding, errors="ignore"))

    def parse(**extra: Any) -> pd.DataFrame:
        with warnings.catch_warnings():
            # Without this, pandas drops the extra fields of a line and only warns.
            warnings.simplefilter("error", pd.errors.ParserWarning)
            frame: pd.DataFrame = pd.read_csv(
                path, sep=delimiter, encoding=encoding, low_memory=False, **extra
            )
            return frame

    frame = _parse_with_markers(parse, options)
    notes: list[str] = []
    if not (isinstance(frame.index, pd.RangeIndex) and frame.index.start == 0) and len(frame):
        # The lines have more fields than the header, so pandas used the first ones as an index.
        frame = frame.reset_index()
        if frame.iloc[:, -1].isna().all():  # each line ends with a delimiter
            names = frame.columns[1:]
            frame = frame.iloc[:, :-1].set_axis(names, axis=1)
            notes.append(
                "Each line ends with an extra delimiter; the empty last field was dropped."
            )
        else:
            notes.append(
                "The lines have more fields than the header, so the first field was read as an "
                "unnamed column."
            )
        return frame, notes
    frame, renamed = _restore_names(frame, parse)
    return frame, notes + renamed


def _parse_with_markers(
    parse: Callable[..., pd.DataFrame], options: dict[str, Any]
) -> pd.DataFrame:
    """Read the file, and read it again if it has missing-value markers with spaces around them.

    pandas only knows exact markers. Blanking the cells afterwards would leave a column of numbers
    stored as text.
    """
    frame = parse(**options)
    markers = {str(m) for m in options["na_values"]}
    padded: set[str] = set()
    for _, column in frame.items():
        if not pd.api.types.is_numeric_dtype(column.dtype):
            texts = (v for v in column.unique() if isinstance(v, str))
            padded |= {v for v in texts if v != v.strip() and v.strip() in markers}
    return parse(**{**options, "na_values": sorted(markers | padded)}) if padded else frame


def _restore_names(
    frame: pd.DataFrame, parse: Callable[..., pd.DataFrame]
) -> tuple[pd.DataFrame, list[str]]:
    """pandas renames a repeated ``a`` to ``a.1``. Read the header again and use ``a__2``."""
    header = parse(header=None, nrows=1, dtype=str, keep_default_na=False)
    if header.empty or header.shape[1] != frame.shape[1]:
        return frame, []
    raw = [str(v) for v in header.iloc[0]]
    given = [r if r not in ("", "nan") else str(c) for r, c in zip(raw, frame.columns, strict=True)]
    names, notes = unique_names(given)
    return (frame.set_axis(names, axis=1), notes) if notes else (frame, [])


def _delimiter(suffix: str, head: str) -> str:
    if suffix == ".tsv":
        return "\t"
    if suffix == ".csv":
        first = next(iter(csv.reader(io.StringIO(head))), [])
        if len(first) != 1 or not any(d in first[0] for d in _DELIMITERS[1:]):
            return ","
    try:
        return csv.Sniffer().sniff(head, delimiters=_DELIMITERS).delimiter
    except csv.Error:  # one column, most likely
        return ","


def _need(package: str, path: Path) -> None:
    if find_spec(package) is None:
        raise InputError(
            f"Reading {path.suffix} files needs the package {package!r}.",
            code=ErrorCode.MISSING_EXTRA,
            hint='Install the extra "io": pip install "data-surveyor[io]"',
            details={"extra": "io", "package": package},
        )
