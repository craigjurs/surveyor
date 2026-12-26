"""The two reference tables of series, reduced from what their sources publish.

    python -m benchmarks.reference_series            build both into data/reference/
    python -m benchmarks.reference_series walmart    build one

``walmart`` is the data of the M5 competition: the units sold each day of every item in ten
stores. The published table has 30,490 series and 120 MB, so the units are added up to one
series for each store and category, 30 in all. ``tourism`` is the table of overnight trips in
Australia that comes with the textbook "Forecasting: Principles and Practice", turned from a
spreadsheet into CSV with nothing added or left out.

Each source is checked against the SHA-256 in ``data/reference/datasets.toml``, and so is each
table that is built. The built tables are in git, so nothing here runs in a test or in a survey.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path
from xml.etree import ElementTree

import pandas as pd

from benchmarks.reference import REFERENCE_DIR, download, registry
from benchmarks.sources import HashMismatchError

SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LEVELS = {"state_id": "state", "store_id": "store", "cat_id": "category"}
EVENTS = {
    "event_name_1": "event",
    "event_type_1": "event_type",
    "event_name_2": "second_event",
    "event_type_2": "second_event_type",
}


def walmart_sales(items: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Units of each day for each store and category: the items of a category added up."""
    days = [column for column in items.columns if column.startswith("d_")]
    dates = calendar.set_index("d")["date"]
    totals = items.groupby(list(LEVELS), sort=True)[days].sum().rename(columns=dates.to_dict())
    long = totals.melt(var_name="date", value_name="units", ignore_index=False).reset_index()
    long = long.rename(columns=LEVELS).sort_values([*LEVELS.values(), "date"], kind="stable")
    return long[["date", *LEVELS.values(), "units"]].astype({"units": int}).reset_index(drop=True)


def walmart_calendar(calendar: pd.DataFrame) -> pd.DataFrame:
    """What is known ahead of each day: weekday, events, and the days of food assistance."""
    states = [column for column in calendar.columns if column.startswith("snap_")]
    return calendar[["date", "weekday", *EVENTS, *states]].rename(columns=EVENTS)


def sheet_rows(workbook: bytes) -> list[list[str]]:
    """Cells of the first sheet of an .xlsx file, row by row, as text.

    Read from the XML of the file, because openpyxl refuses the style part of the tourism
    workbook. Numbers keep the digits that the file holds.
    """
    with zipfile.ZipFile(io.BytesIO(workbook)) as archive:
        names = archive.namelist()
        strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            shared = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            strings = [
                "".join(part.text or "" for part in item.iter(f"{SHEET}t"))
                for item in shared.findall(f"{SHEET}si")
            ]
        first = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))[0]
        sheet = ElementTree.fromstring(archive.read(first))
    rows = []
    for row in sheet.iter(f"{SHEET}row"):
        cells: dict[int, str] = {}
        for cell in row.findall(f"{SHEET}c"):
            value = cell.find(f"{SHEET}v")
            if value is None or value.text is None:
                continue
            letters = re.match(r"[A-Z]+", cell.get("r", "A"))
            column = _column_number(letters.group() if letters else "A")
            cells[column] = strings[int(value.text)] if cell.get("t") == "s" else value.text
        rows.append([cells.get(i, "") for i in range(max(cells, default=-1) + 1)])
    return rows


def _column_number(letters: str) -> int:
    number = 0
    for letter in letters:
        number = number * 26 + ord(letter) - ord("A") + 1
    return number - 1


def tourism_trips(workbook: bytes) -> pd.DataFrame:
    """The sheet as a table: quarter, region, state, purpose of travel, trips in thousands."""
    header, *rows = sheet_rows(workbook)
    table = pd.DataFrame(rows, columns=[name.lower() for name in header])
    table["trips"] = table["trips"].astype(float)
    return table


def build_walmart(source: bytes) -> dict[str, pd.DataFrame]:
    with zipfile.ZipFile(io.BytesIO(source)) as archive:
        calendar = pd.read_csv(io.BytesIO(archive.read("calendar.csv")))
        items = pd.read_csv(io.BytesIO(archive.read("sales_train_evaluation.csv")))
    return {
        "sales.csv": walmart_sales(items, calendar),
        "calendar.csv": walmart_calendar(calendar),
    }


def build_tourism(source: bytes) -> dict[str, pd.DataFrame]:
    return {"tourism.csv": tourism_trips(source)}


BUILDERS: dict[str, Callable[[bytes], dict[str, pd.DataFrame]]] = {
    "walmart": build_walmart,
    "tourism": build_tourism,
}


def build(
    name: str, folder: Path = REFERENCE_DIR, fetch: Callable[[str], bytes] = download
) -> list[Path]:
    """Download the source of one dataset, check it, and write its tables. Returns their paths."""
    entry = registry(folder)[name]
    source = fetch(entry["url"])
    actual = hashlib.sha256(source).hexdigest()
    if actual != entry["source_sha256"]:
        raise HashMismatchError(
            f"{entry['url']} has SHA-256 {actual}, expected {entry['source_sha256']}"
        )
    paths = []
    for file, table in BUILDERS[name](source).items():
        body = table.to_csv(index=False, lineterminator="\n").encode()
        actual = hashlib.sha256(body).hexdigest()
        expected = entry["sha256"].get(file)
        if actual != expected:
            raise HashMismatchError(f"{name}/{file} has SHA-256 {actual}, expected {expected}")
        path = folder / name / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        paths.append(path)
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m benchmarks.reference_series", description=__doc__
    )
    parser.add_argument("dataset", nargs="?", choices=sorted(BUILDERS), help="build this one only")
    args = parser.parse_args(argv)
    for name in [args.dataset] if args.dataset else sorted(BUILDERS):
        for path in build(name):
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
