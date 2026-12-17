from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import surveyor
from surveyor import TaskSpec, survey
from surveyor.api import dataset_fingerprint
from surveyor.core.errors import InputError


def test_public_names() -> None:
    for name in ("survey", "Report", "TaskSpec", "SurveyConfig", "__version__"):
        assert hasattr(surveyor, name)


def test_a_path_gives_the_file_name_only(iris_path: Path) -> None:
    for data in (iris_path, str(iris_path)):
        report = survey(data)
        assert report.dataset.source == "iris.csv"
        assert (report.dataset.n_rows, report.dataset.n_columns) == (150, 5)
        assert str(iris_path.parent) not in report.model_dump_json()


def test_shortcuts_fill_the_task(small: pd.DataFrame) -> None:
    report = survey(small, target="c", time="n")
    assert (report.task.target, report.task.time) == ("c", "n")


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"task": "classification"}, "INVALID_TASK"),
        ({"task": "magic"}, "INVALID_TASK"),
        ({"target": "gone"}, "TARGET_NOT_FOUND"),
        ({"time": "gone"}, "COLUMN_NOT_FOUND"),
        ({"task": TaskSpec(text="gone")}, "COLUMN_NOT_FOUND"),
    ],
)
def test_bad_tasks(small: pd.DataFrame, kwargs: dict[str, object], code: str) -> None:
    with pytest.raises(InputError) as caught:
        survey(small, **kwargs)  # type: ignore[arg-type]
    assert caught.value.code.value == code
    assert caught.value.hint


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("gone.csv", None, "INPUT_NOT_FOUND"),
        ("data.xls", b"x", "UNSUPPORTED_FORMAT"),
        ("data", b"x", "UNSUPPORTED_FORMAT"),
        ("empty.csv", b"", "INPUT_UNREADABLE"),
        ("ragged.csv", b"a,b\n1,2\nsecret,2,3,4\n", "INPUT_UNREADABLE"),
        ("binary.csv", b"a\n\x00\x01\n", "INPUT_UNREADABLE"),
    ],
)
def test_bad_files(tmp_path: Path, name: str, content: bytes | None, code: str) -> None:
    if content is not None:
        (tmp_path / name).write_bytes(content)
    with pytest.raises(InputError) as caught:
        survey(tmp_path / name)
    assert caught.value.code.value == code
    assert "secret" not in caught.value.message


@pytest.mark.parametrize(
    "df",
    [
        pd.DataFrame(),
        pd.DataFrame({"a": []}),
        pd.DataFrame(index=range(3)),
        pd.DataFrame({0: [1], 1: ["x"]}),
        pd.DataFrame([[1, 2]], columns=["a", "a"]),
        pd.DataFrame({"a": [[1], {"b": 2}]}),
    ],
    ids=["empty", "no-rows", "no-columns", "int-names", "repeated-names", "nested-cells"],
)
def test_odd_frames_still_give_a_report(df: pd.DataFrame) -> None:
    report = survey(df)
    assert report.dataset.n_columns == df.shape[1]
    assert [r.check_id for r in report.results if r.error] == []


def test_fingerprint_tracks_content_names_and_types() -> None:
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    prints = {
        dataset_fingerprint(df),
        dataset_fingerprint(df.rename(columns={"a": "z"})),
        dataset_fingerprint(df.astype({"a": "float64"})),
        dataset_fingerprint(df.assign(a=[1, 3])),
    }
    assert len(prints) == 4
    assert dataset_fingerprint(df) == dataset_fingerprint(df.copy())


def test_missing_rates(small: pd.DataFrame) -> None:
    assert [c.missing_rate for c in survey(small).dataset.columns] == [0.25, 0.0, 0.0]
