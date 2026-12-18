from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from surveyor import io, survey
from surveyor.core.errors import ErrorCode, InputError

FRAME = pd.DataFrame({"n": [1, 2, 3], "x": [0.5, None, 2.5], "c": ["a", "b", "a"]})


def write(path: Path, content: str | bytes) -> Path:
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return path


@pytest.mark.req("R-01.1")
@pytest.mark.parametrize(
    "name", ["d.csv", "d.tsv", "d.txt", "d.parquet", "d.xlsx", "d.json", "d.jsonl", "D.CSV"]
)
def test_every_format_gives_the_same_data(tmp_path: Path, name: str) -> None:
    path = tmp_path / name
    kind = path.suffix.lower()
    if kind == ".parquet":
        pytest.importorskip("pyarrow")
        FRAME.to_parquet(path)
    elif kind == ".xlsx":
        pytest.importorskip("openpyxl")
        FRAME.to_excel(path, index=False)
    elif kind in (".json", ".jsonl"):
        FRAME.to_json(path, orient="records", lines=kind == ".jsonl")
    else:
        FRAME.to_csv(path, index=False, sep={".tsv": "\t", ".txt": "|"}.get(kind, ","))
    loaded = io.load(path)
    pd.testing.assert_frame_equal(loaded, FRAME, check_dtype=False)
    assert loaded["n"].tolist() == [1, 2, 3]


@pytest.mark.req("R-01.1")
def test_a_frame_passes_through() -> None:
    assert io.load(FRAME) is FRAME


@pytest.mark.req("R-01.1")
def test_excel_sheet(tmp_path: Path) -> None:
    pytest.importorskip("openpyxl")
    with pd.ExcelWriter(tmp_path / "d.xlsx") as writer:
        FRAME.to_excel(writer, sheet_name="one", index=False)
        pd.DataFrame({"z": [9]}).to_excel(writer, sheet_name="two", index=False)
    assert list(io.load(tmp_path / "d.xlsx")) == ["n", "x", "c"]
    assert io.load(tmp_path / "d.xlsx", sheet="two")["z"].tolist() == [9]
    with pytest.raises(InputError, match="Could not read"):
        io.load(tmp_path / "d.xlsx", sheet="three")


@pytest.mark.req("R-01.2")
def test_unsupported_formats_list_the_supported_ones(tmp_path: Path) -> None:
    for path in (write(tmp_path / "d.xls", "x"), tmp_path):
        with pytest.raises(InputError) as caught:
            io.load(path)
        assert caught.value.code is ErrorCode.UNSUPPORTED_FORMAT
        assert all(suffix in caught.value.hint for suffix in io.SUPPORTED)


@pytest.mark.req("R-01.2")
@pytest.mark.parametrize(("name", "package"), [("d.parquet", "pyarrow"), ("d.xlsx", "openpyxl")])
def test_a_missing_extra_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, package: str
) -> None:
    monkeypatch.setattr(io.files, "find_spec", lambda _: None)
    with pytest.raises(InputError) as caught:
        io.load(write(tmp_path / name, "x"))
    assert caught.value.code is ErrorCode.MISSING_EXTRA
    assert package in caught.value.message
    assert "data-surveyor[io]" in caught.value.hint


@pytest.mark.req("R-01.3")
def test_repeated_names_get_suffixes_and_a_warning(tmp_path: Path) -> None:
    path = write(tmp_path / "d.csv", "a,a,a__2,a,b.1,b.1,\n1,2,3,4,5,6,7\n")
    loaded = io.read(path)
    assert list(loaded.frame) == ["a", "a__3", "a__2", "a__4", "b.1", "b.1__2", "Unnamed: 6"]
    assert len(loaded.warnings) == 2
    assert survey(path).dataset.warnings == loaded.warnings

    report = survey(pd.DataFrame([[1, 2, 3]], columns=["a", "a", 7]))
    assert [c.name for c in report.dataset.columns] == ["a", "a__2", "7"]
    assert len(report.dataset.warnings) == 1


@pytest.mark.req("R-01.3")
def test_repeated_names_in_excel(tmp_path: Path) -> None:
    pytest.importorskip("openpyxl")
    pd.DataFrame([[1, 2]], columns=["a", "a"]).to_excel(tmp_path / "d.xlsx", index=False)
    assert list(io.load(tmp_path / "d.xlsx")) == ["a", "a__2"]


@pytest.mark.req("R-01.3")
def test_json_values_are_not_converted(tmp_path: Path) -> None:
    records = [{"zip": "02134", "created_at": "2021-01-02", "n": 1}, {"zip": "10001", "n": 2}]
    frame = io.load(write(tmp_path / "d.json", json.dumps(records)))
    assert frame["zip"].tolist() == ["02134", "10001"]
    assert frame["created_at"].iloc[0] == "2021-01-02"


def test_missing_markers(tmp_path: Path) -> None:
    markers = ["", "NA", "N/A", "null", "NULL", "None", "nan", "NaN", "-", "?", "n/a", "#N/A"]
    path = write(tmp_path / "d.csv", "k,v\n" + "".join(f"k,{m}\n" for m in markers) + "k,x\n")
    assert io.load(path)["v"].isna().tolist() == [True] * 12 + [False]
    assert io.load(path, na_values=["?"])["v"].isna().sum() == 1
    report = survey(path, config={"io": {"na_values": ["?"]}})
    assert report.dataset.columns[1].n_missing == 1


@pytest.mark.req("R-01.1")
def test_markers_with_spaces_do_not_turn_numbers_into_text(tmp_path: Path) -> None:
    path = write(tmp_path / "d.csv", "n,c\n1, ?\n ?,b - c\n NA ,-x\n4, d\n")
    frame = io.load(path)
    assert frame["n"].dtype == "float64"
    assert frame["n"].isna().tolist() == [False, True, True, False]
    assert frame["c"].tolist()[1:] == ["b - c", "-x", " d"]
    assert frame["c"].isna().tolist() == [True, False, False, False]


def test_thousands_setting(tmp_path: Path) -> None:
    path = write(tmp_path / "d.csv", 'n\n"1,234"\n"5"\n')
    assert io.load(path, thousands=",")["n"].tolist() == [1234, 5]
    assert survey(path, config={"io": {"thousands": ","}}).dataset.columns[0].dtype == "int64"


@pytest.mark.parametrize(
    ("content", "encoding", "warned"),
    [
        ("a\né\n".encode(), "utf-8", False),
        ("﻿a\né\n".encode(), "utf-8-sig", False),
        ("a\né\n".encode("latin-1"), "latin-1", True),
        (b"a\n" + b"x\n" * 70_000 + b"\xe9\n", "latin-1", True),
    ],
    ids=["utf-8", "byte-order-mark", "latin-1", "latin-1-late"],
)
def test_encodings(tmp_path: Path, content: bytes, encoding: str, warned: bool) -> None:
    loaded = io.read(write(tmp_path / "d.csv", content))
    assert loaded.encoding == encoding
    assert list(loaded.frame) == ["a"]
    assert loaded.frame["a"].iloc[-1] == "é"
    assert bool(loaded.warnings) is warned


def test_a_given_encoding_is_the_only_one_tried(tmp_path: Path) -> None:
    path = write(tmp_path / "d.csv", "a\né\n".encode("cp1252"))
    assert io.load(path, encoding="cp1252")["a"].tolist() == ["é"]
    with pytest.raises(InputError):
        io.load(path, encoding="ascii")


@pytest.mark.parametrize(
    ("name", "content", "options", "shape"),
    [
        ("d.csv", "a;b\n1;2\n3;4\n", {}, (2, 2)),
        ("d.csv", "a:b\n1:2\n", {"sep": ":"}, (1, 2)),
        ("d.csv", '"a;b",c\n1,2\n', {}, (1, 2)),
        ("d.csv", "only\nx\ny\n", {}, (2, 1)),
        ("d.txt", "only\nx\ny\n", {}, (2, 1)),
        ("d.txt", "a\tb\n1\t2\n3\t4\n", {}, (2, 2)),
        ("d.csv", "a,b\n", {}, (0, 2)),
    ],
)
def test_delimiters(
    tmp_path: Path, name: str, content: str, options: dict[str, Any], shape: tuple[int, int]
) -> None:
    assert io.load(write(tmp_path / name, content), **options).shape == shape


def test_lines_longer_than_the_header_keep_their_data(tmp_path: Path) -> None:
    named = io.read(write(tmp_path / "r.csv", "a,b\nr1,1,2\nr2,3,4\n"))
    assert named.frame.iloc[:, 0].tolist() == ["r1", "r2"]
    assert named.frame["a"].tolist() == [1, 3]
    trailing = io.read(write(tmp_path / "t.csv", "a,b\n1,2,\n3,4,\n"))
    assert trailing.frame.to_dict("list") == {"a": [1, 3], "b": [2, 4]}
    assert len(named.warnings) == len(trailing.warnings) == 1


def test_a_named_parquet_index_is_data(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    FRAME.set_index("n").to_parquet(tmp_path / "d.parquet")
    assert list(io.load(tmp_path / "d.parquet")) == ["n", "x", "c"]


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("d.json", '{"a": "secret"}'),
        ("d.json", '["secret"]'),
        ("d.jsonl", '{"a": 1}\nsecret\n'),
        ("d.parquet", "secret"),
        ("d.xlsx", "secret"),
        ("d.csv", "a\n1\n".encode("utf-16")),
        ("d.csv", ""),
    ],
)
def test_unreadable_files_do_not_leak(tmp_path: Path, name: str, content: str | bytes) -> None:
    if name.endswith(("parquet", "xlsx")):
        pytest.importorskip({"parquet": "pyarrow", "xlsx": "openpyxl"}[name[2:]])
    with pytest.raises(InputError) as caught:
        io.load(write(tmp_path / name, content))
    assert caught.value.code is ErrorCode.INPUT_UNREADABLE
    assert "secret" not in caught.value.message + caught.value.hint
