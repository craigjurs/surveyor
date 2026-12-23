"""The Spark path on a real local Spark session (SPEC-09 R-09.6, R-09.7 and R-09.26).

The other connector tests use stand-ins, whose sampling filter is not Spark's. These tests run the
real ``pmod(xxhash64(...))`` filter, the real type names and the real ``saveAsTable``. They need
pyspark and Java, so they are skipped where pyspark is not installed. CI runs them in a job of
their own.
"""

from __future__ import annotations

import datetime as dt
import decimal
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import surveyor
from surveyor import io
from surveyor.config import SurveyConfig
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.task import TaskSpec, TaskType
from surveyor.io import sinks
from surveyor.io.sources import spark as spark_source

pyspark_sql = pytest.importorskip("pyspark.sql")
pytestmark = pytest.mark.slow

ORDERS = "uc://spark_catalog.default.orders"


@pytest.fixture(scope="module")
def session(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Any]:
    home = tmp_path_factory.mktemp("spark")
    made = (
        pyspark_sql.SparkSession.builder.master("local[2]")
        .appName("surveyor-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.warehouse.dir", str(home / "warehouse"))
        .config("spark.driver.extraJavaOptions", f"-Dderby.system.home={home / 'derby'}")
        .getOrCreate()
    )
    yield made
    made.stop()


@pytest.fixture(scope="module")
def copies() -> pd.DataFrame:
    """20,000 rows where every row appears four times."""
    rng = np.random.default_rng(3)
    base = pd.DataFrame(
        {
            "customer": rng.integers(0, 2000, 5000),
            "x": rng.normal(size=5000).round(6),
            "label": rng.choice(["a", "b", None], 5000),  # type: ignore[arg-type]
        }
    )
    return pd.concat([base] * 4, ignore_index=True)


@pytest.fixture(scope="module")
def orders(session: Any, copies: pd.DataFrame) -> Any:
    frame = session.createDataFrame(copies)
    frame.write.mode("overwrite").saveAsTable("default.orders")
    return session.table("default.orders")


def limit(rows: int, seed: int = 0) -> SurveyConfig:
    return SurveyConfig(seed=seed, connectors={"max_load_rows": rows})  # type: ignore[arg-type]


@pytest.mark.req("R-09.7")
def test_spark_samples_the_same_rows_every_time(orders: Any, copies: pd.DataFrame) -> None:
    def key(frame: pd.DataFrame) -> pd.DataFrame:
        return frame.sort_values(["customer", "x"]).reset_index(drop=True)

    first = io.resolve(orders, config=limit(5000))
    again = io.resolve(orders, config=limit(5000))
    other = io.resolve(orders, config=limit(5000, seed=1))
    pd.testing.assert_frame_equal(key(first.frame), key(again.frame))
    assert not key(first.frame).equals(key(other.frame))
    assert first.info.sampling_method == "hash_rows" and first.info.total_rows == 20_000
    assert 0.225 <= first.info.sample_fraction <= 0.275  # within 10% of the 0.25 asked for
    # Each row came four times and is kept four times or not at all, also where a value is null.
    sizes = first.frame.groupby(["customer", "x"], dropna=False).size()
    assert set(sizes) == {4}
    assert first.frame["label"].isna().any()

    whole = io.resolve(orders, config=limit(20_000))
    assert whole.info.sampling_method == "none" and len(whole.frame) == 20_000


@pytest.mark.req("R-09.7")
def test_spark_keeps_groups_whole(orders: Any, copies: pd.DataFrame) -> None:
    loaded = io.resolve(orders, task=TaskSpec(groups=["customer"]), config=limit(5000))
    assert loaded.info.sampling_method == "hash_groups"
    kept = set(loaded.frame["customer"])
    assert len(loaded.frame) == int(copies["customer"].isin(kept).sum())
    assert 0.15 <= len(kept) / copies["customer"].nunique() <= 0.35

    forecasting = TaskSpec(type=TaskType.FORECASTING, target="x", time="x")
    with pytest.raises(InputError) as error:
        io.resolve(orders, task=forecasting, config=limit(5000))
    assert error.value.code is ErrorCode.TOO_LARGE_FOR_TASK


@pytest.mark.req("R-09.6")
def test_a_table_is_read_through_the_running_session(session: Any, orders: Any) -> None:
    assert spark_source.active_session() is not None
    report = surveyor.survey(ORDERS, config={"connectors": {"max_load_rows": 5000}})
    data = report.dataset
    assert data.source_ref == ORDERS and data.total_rows == 20_000
    assert data.sampling_method == "hash_rows" and data.loaded_rows == data.n_rows
    assert data.table_version is None  # not a Delta table, so it has no history
    assert surveyor.profile_data(ORDERS).n_rows == 20_000

    with pytest.raises(InputError) as error:
        surveyor.survey("uc://spark_catalog.default.no_such_table")
    assert error.value.code is ErrorCode.INPUT_NOT_FOUND


@pytest.mark.req("R-09.2")
def test_spark_types_arrive_as_pandas_types(session: Any) -> None:
    rows = [
        (1, decimal.Decimal("1.50"), dt.date(2026, 1, 1), dt.datetime(2026, 1, 1, 9), True, ["x"]),
        (2, None, None, None, False, []),
        (3, decimal.Decimal("3.25"), dt.date(2026, 1, 3), dt.datetime(2026, 1, 3, 9), True, None),
    ]
    schema = "n BIGINT, price DECIMAL(10,2), day DATE, at TIMESTAMP, ok BOOLEAN, tags ARRAY<STRING>"
    loaded, info = io.resolve(session.createDataFrame(rows, schema=schema))
    assert list(loaded.columns) == ["n", "price", "day", "at", "ok"]
    assert loaded["price"].dtype == "float64" and loaded["price"].isna().sum() == 1
    assert str(loaded["day"].dtype).startswith("datetime64")
    assert str(loaded["at"].dtype).startswith("datetime64") and loaded["at"].dt.tz is None
    assert loaded["ok"].dtype == bool
    assert "tags (array)" in info.warnings[0]


@pytest.mark.req("R-09.26")
def test_reports_are_appended_to_tables_through_spark(session: Any, tmp_path: Path) -> None:
    frame = pd.DataFrame({"a": range(300), "b": [i % 7 for i in range(300)]})
    first = surveyor.survey(frame)
    second = surveyor.survey(frame.assign(b=None))
    sink = sinks.UnityCatalogSink("uc://spark_catalog.default")
    stored = sink.write(first)
    assert stored.runs_table == "spark_catalog.default.surveyor_runs"
    assert not stored.already_stored and sink.write(first).already_stored
    sink.write(second)

    runs = session.table("default.surveyor_runs").toPandas()
    checks = session.table("default.surveyor_checks").toPandas()
    assert sorted(runs["run_id"]) == sorted([first.run_id, second.run_id])
    assert list(runs.columns) == [name for name, _ in sinks.RUNS_COLUMNS]
    assert len(checks) == len(first.results) + len(second.results)
    assert surveyor.diff(first.run_id, second.run_id, sink="uc://spark_catalog.default") == (
        surveyor.diff(first, second)
    )
