from __future__ import annotations

import time
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from surveyor import profile_data, survey
from surveyor.config import SurveyConfig
from surveyor.core.errors import ConfigError, InputError
from surveyor.core.schema import ColumnType
from surveyor.profile import (
    LEADING_ZEROS,
    LOW_CARDINALITY,
    NUMBERS_AS_TEXT,
    REPEATING_KEY,
    THOUSANDS,
    infer_schema,
    numeric_values,
)

N = 200
RNG = np.random.default_rng(0)
DAYS = pd.date_range("2021-01-01", periods=N)
WORDS = "the parcel arrived late and the box was open"

# Column name -> (values, expected type, expected note).
CASES: dict[str, tuple[Any, str, str | None]] = {
    "empty": ([None] * N, "empty", None),
    "constant": (["x"] * N, "constant", None),
    "constant_with_gaps": ([1.0, None] * (N // 2), "constant", None),
    "flag": ([True, False] * (N // 2), "boolean", None),
    "zero_one": ([0, 1] * (N // 2), "boolean", None),
    "zero_one_gaps": ([0.0, 1.0, None, 1.0] * (N // 4), "boolean", None),
    "yn": (["Y", "N"] * (N // 2), "boolean", None),
    "yes_no_spaces": ([" Yes", "no "] * (N // 2), "boolean", None),
    "two_spellings": (["Yes", "yes "] * (N // 2), "categorical", None),
    "one_two": ([1, 2] * (N // 2), "numeric_discrete", LOW_CARDINALITY),
    "stamp": (DAYS, "datetime", None),
    "date_objects": ([date(2021, 1, 1 + i % 28) for i in range(N)], "datetime", None),
    "iso_text": (DAYS.strftime("%Y-%m-%d"), "datetime", None),
    "mixed_dates": (
        [d.strftime(["%Y-%m-%d", "%d %b %Y", "%m/%d/%Y"][i % 3]) for i, d in enumerate(DAYS)],
        "datetime",
        None,
    ),
    "years_as_text": (
        [str(1990 + i % 15) for i in range(N)],
        "numeric_discrete",
        f"{NUMBERS_AS_TEXT}|{LOW_CARDINALITY}",
    ),
    "real": (RNG.normal(size=N), "numeric_continuous", None),
    "real_text": (
        [f"{v:.4f}" for v in RNG.random(N)],
        "numeric_continuous",
        NUMBERS_AS_TEXT,
    ),
    "amount": (RNG.permutation(N) * 7, "numeric_continuous", None),
    "stars": ([1, 2, 3, 4, 5] * (N // 5), "numeric_discrete", LOW_CARDINALITY),
    "duration": (pd.to_timedelta(np.arange(N), unit="h"), "numeric_continuous", None),
    "customer_id": (range(1000, 1000 + N), "identifier", None),
    "row_index": (range(N, 0, -1), "identifier", None),
    "shuffled_id": (RNG.permutation(N), "identifier", None),
    "user_key": (RNG.permutation(N) % (N // 4), "identifier", REPEATING_KEY),
    "store_id": (np.arange(N) % 30, "identifier", REPEATING_KEY),
    "region_id": (np.arange(N) % 8, "numeric_discrete", LOW_CARDINALITY),
    "price_index": (RNG.permutation(N), "numeric_continuous", None),
    "turkey": (RNG.permutation(N), "numeric_continuous", None),
    "zip": ([f"0{2134 + i % 40}" for i in range(N)], "categorical", LEADING_ZEROS),
    "price": ([f"{1 + i % 9},{100 + i}" for i in range(N)], "identifier", THOUSANDS),
    "colour": (["red", "green", "blue", "grey"] * (N // 4), "categorical", None),
    "category": (pd.Categorical([1, 2, 3, 4] * (N // 4)), "categorical", None),
    "code": ([f"A{i}x" for i in range(N)], "identifier", None),
    "comment": ([f"{WORDS} {i}" for i in range(N)], "text", None),
    "long_token": (["x" * 60 + str(i) for i in range(N)], "text", None),
    "lists": ([[i % 3] for i in range(N)], "categorical", None),
}


@pytest.mark.req("R-01.4")
@pytest.mark.parametrize("name", CASES)
def test_inferred_types(name: str) -> None:
    values, expected, note = CASES[name]
    found = infer_schema(pd.DataFrame({name: values}))[name]
    assert found.inferred.value == expected
    assert sorted(found.notes) == sorted(note.split("|") if note else [])
    assert not found.overridden


@pytest.mark.req("R-01.4")
def test_every_type_is_covered() -> None:
    assert {expected for _, expected, _ in CASES.values()} == {t.value for t in ColumnType}


@pytest.mark.req("R-01.4")
def test_counts() -> None:
    found = infer_schema(pd.DataFrame({"a": ["x", "x", "y", None]}))["a"]
    assert (found.n_missing, found.missing_rate, found.n_unique) == (1, 0.25, 2)
    assert found.unique_ratio == pytest.approx(2 / 3)
    assert infer_schema(pd.DataFrame({"a": []}))["a"].inferred is ColumnType.EMPTY


def test_short_columns_are_not_identifiers() -> None:
    codes = pd.DataFrame({"code": [f"A{i}x" for i in range(49)]})
    assert infer_schema(codes)["code"].inferred is ColumnType.CATEGORICAL


def test_text_tests_use_a_repeatable_sample() -> None:
    df = pd.DataFrame({"v": ["1"] * 5000 + ["one"] * 5000})
    config = SurveyConfig.model_validate({"profile": {"max_rows": 50}})
    first = infer_schema(df, config=config)
    assert first == infer_schema(df, config=config)
    # A sample from the top of the column would see only numbers.
    assert NUMBERS_AS_TEXT not in first["v"].notes


@pytest.mark.req("R-01.5")
def test_overrides(tmp_path: Path) -> None:
    df = pd.DataFrame({"code": [1, 2, 3] * 20, "x": RNG.normal(size=60)})
    report = survey(df, schema={"code": "categorical"})
    assert report.dataset.schema_overrides == {"code": "categorical"}
    code = report.dataset.columns[0]
    assert (code.inferred, code.overridden, code.n_unique) == ("categorical", True, 3)
    assert not report.dataset.columns[1].overridden

    (tmp_path / "surveyor.toml").write_text('[schema]\ncode = "categorical"\nx = "text"\n')
    assert survey(df).dataset.schema_overrides == {"code": "categorical", "x": "text"}
    both = survey(df, schema={"code": "identifier"})
    assert both.dataset.schema_overrides == {"code": "identifier", "x": "text"}
    assert both.config_digest != report.config_digest


@pytest.mark.req("R-01.5")
def test_bad_overrides() -> None:
    df = pd.DataFrame({"a": [1]})
    with pytest.raises(InputError) as caught:
        survey(df, schema={"b": "text"})
    assert caught.value.code.value == "COLUMN_NOT_FOUND"
    with pytest.raises(ConfigError, match=r"schema\.a"):
        survey(df, schema={"a": "colour"})


@pytest.mark.req("R-01.6")
def test_the_report_holds_the_profile() -> None:
    df = pd.DataFrame({name: values for name, (values, _, _) in CASES.items()})
    report = survey(df)
    expected = infer_schema(df)
    assert [c.name for c in report.dataset.columns] == list(expected)
    for column in report.dataset.columns:
        info = vars(expected[column.name])
        assert column.model_dump() == {**info, "inferred": info["inferred"].value}
    assert [r.check_id for r in report.results if r.error] == []


def test_numeric_values() -> None:
    column = pd.Series(["1.5", "x", None, "1,000"], name="a")
    assert numeric_values(column, ",").tolist()[::3] == [1.5, 1000.0]
    assert numeric_values(column).isna().tolist() == [False, True, True, True]
    nullable = pd.Series([1, None], dtype="Int64")
    assert numeric_values(nullable).isna().tolist() == [False, True]


def sales(stores: int = 4, days: int = 30) -> pd.DataFrame:
    when = np.repeat(pd.date_range("2021-01-01", periods=days).strftime("%Y-%m-%d"), stores)
    n = len(when)
    return pd.DataFrame(
        {
            "order_id": range(n),
            "day": when,
            "store": [f"S{i % stores}" for i in range(n)],
            "store_id": [10 + i % stores for i in range(n)],
            "note": [f"{WORDS} {i}" for i in range(n)],
            "country": ["DE", "FR", "IT"] * (n // 3),
            "sales_total": RNG.normal(size=n),
            "units": RNG.integers(0, 500, size=n),
        }
    )


@pytest.mark.req("R-01.11")
def test_candidates() -> None:
    found = profile_data(sales()).candidates
    assert [c.name for c in found.target] == ["sales_total", "units"]
    assert [c.name for c in found.time] == ["day"]
    assert [c.name for c in found.groups] == ["store", "store_id", "country"]
    assert [c.name for c in found.text] == ["note"]
    assert all(c.reason for _, group in found for c in group)


@pytest.mark.req("R-01.11")
@pytest.mark.parametrize(
    ("name", "is_target"),
    [
        *[(name, True) for name in ("y", "Y", "y_true", "Class", "sale_price", "defaulted")],
        *[(name, False) for name in ("country", "salary", "city")],
    ],
)
def test_target_names(name: str, is_target: bool) -> None:
    df = pd.DataFrame({name: RNG.normal(size=60), "last": RNG.normal(size=60)})
    assert (name in [c.name for c in profile_data(df).candidates.target]) is is_target


@pytest.mark.req("R-01.12")
def test_profile_masks_labels() -> None:
    df = pd.DataFrame({"city": ["Oslo"] * 60 + ["Rome"] * 36 + ["Hamlet"] * 4, "x": range(100)})
    df["who"] = [f"person {i}x" for i in range(100)]
    found = profile_data(df)
    assert found.columns[0].top_labels == {"Oslo": 60, "Rome": 36}
    assert found.columns[1].top_labels is found.columns[2].top_labels is None
    text = found.model_dump_json()
    assert "Hamlet" not in text
    assert "person" not in text


@pytest.mark.slow
@pytest.mark.req("R-01.9", "R-01.12")
def test_a_million_rows(tmp_path: Path) -> None:
    pytest.importorskip("pyarrow")
    rng = np.random.default_rng(0)
    df = pd.DataFrame({f"x{i}": rng.normal(size=1_000_000) for i in range(30)})
    for i in range(10):
        df[f"n{i}"] = rng.integers(0, 10 ** (i + 1), size=1_000_000)
        df[f"c{i}"] = rng.choice([f"level {j}" for j in range(5 * (i + 1))], size=1_000_000)
    started = time.perf_counter()
    infer_schema(df)
    assert time.perf_counter() - started < 30
    path = tmp_path / "big.parquet"
    df.to_parquet(path)
    started = time.perf_counter()
    assert profile_data(path).n_rows == 1_000_000
    assert time.perf_counter() - started < 10


@pytest.mark.req("R-01.4")
def test_a_weekday_with_a_time_does_not_crash() -> None:
    times = pd.DataFrame({"arrival": ["9:05 a.m.", "Thu  20:00"] * 50})
    assert infer_schema(times)["arrival"].inferred in {"datetime", "categorical"}


@pytest.mark.req("R-01.4")
def test_exported_row_numbers_are_identifiers() -> None:
    n = 200
    found = infer_schema(pd.DataFrame({"Unnamed: 0": range(n), "Unnamed: 1": RNG.permutation(n)}))
    assert found["Unnamed: 0"].inferred.value == "identifier"
    assert found["Unnamed: 1"].inferred.value == "numeric_continuous"
