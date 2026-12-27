"""Data references, the Unity Catalog loader and sampling (SPEC-09 R-09.2 to R-09.10, R-09.16)."""

from __future__ import annotations

import datetime as dt
import decimal
import json
import logging
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import surveyor
from surveyor import io
from surveyor.cli.main import app
from surveyor.config import SurveyConfig
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.task import TaskSpec, TaskType
from surveyor.io import sources
from surveyor.io.sources import sampling, spark, tables
from surveyor.io.sources import unity_catalog as uc
from surveyor.testing import synth
from surveyor.testing.fakes import (
    FakeConnection,
    FakeSparkFrame,
    FakeWarehouse,
    apply_filter,
    reference_buckets,
)
from tests.conftest import IRIS, cli_runner

cli = cli_runner()
TABLE = "uc://main.sales.orders"
SMALL = {"connectors": {"max_load_rows": 1000}}


@pytest.fixture(autouse=True)
def _own_sources(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Each test starts with the built-in sources and no Spark session."""
    monkeypatch.setattr(sources, "_sources", {})
    monkeypatch.setattr(spark, "active_session", lambda: None)
    yield


@pytest.fixture
def orders() -> pd.DataFrame:
    return synth.make_tabular(n=5000, seed=1)[0]


@pytest.fixture
def warehouse(orders: pd.DataFrame) -> FakeWarehouse:
    found = FakeWarehouse({"main.sales.orders": orders})
    sources.register_source(uc.UnityCatalogSource(connect=found.connect))
    return found


def settings(**connectors: Any) -> SurveyConfig:
    return SurveyConfig(connectors=connectors)  # type: ignore[arg-type]


def code_of(error: pytest.ExceptionInfo[InputError]) -> ErrorCode:
    return error.value.code


# --- R-09.2: what a reference can be ---


@pytest.mark.req("R-09.2")
def test_resolve_takes_a_frame_a_file_a_table_and_a_spark_frame(
    orders: pd.DataFrame, warehouse: FakeWarehouse
) -> None:
    in_memory = io.resolve(orders)
    assert in_memory.frame is orders
    assert in_memory.info.loader == "dataframe" and in_memory.info.source_ref is None

    from_file = io.resolve(IRIS)
    assert from_file.info.loader == "csv" and from_file.info.source_ref == "iris.csv"
    assert from_file.info.total_rows == from_file.info.loaded_rows == 150

    from_table = io.resolve(TABLE)
    assert from_table.info.loader == "unity_catalog" and from_table.info.source_ref == TABLE
    pd.testing.assert_frame_equal(from_table.frame, orders)

    from_spark = io.resolve(FakeSparkFrame(orders))
    assert from_spark.info.loader == "spark" and from_spark.info.source_ref is None
    pd.testing.assert_frame_equal(from_spark.frame, orders)


@pytest.mark.req("R-09.2")
def test_survey_scan_and_profile_accept_a_table(warehouse: FakeWarehouse) -> None:
    report = surveyor.survey(TABLE, task="classification", target="target")
    assert report.dataset.source_ref == TABLE and report.dataset.n_rows == 5000
    assert surveyor.profile_data(TABLE).n_rows == 5000

    scanned = cli.invoke(
        app, ["scan", TABLE, "--task", "classification", "--target", "target", "--json", "--quiet"]
    )
    assert scanned.exit_code == 0, scanned.output
    assert json.loads(scanned.stdout)["dataset"]["source_ref"] == TABLE
    profiled = cli.invoke(app, ["profile", TABLE, "--json"])
    assert json.loads(profiled.stdout) == surveyor.profile_data(TABLE).model_dump(mode="json")


@pytest.mark.req("R-09.2")
def test_pyspark_is_not_imported_with_the_package() -> None:
    import subprocess

    code = (
        "import sys, surveyor, surveyor.io; "
        "print('pyspark' in sys.modules, 'databricks' in sys.modules)"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.stdout.split() == ["False", "False"], done.stderr[-300:]


@pytest.mark.req("R-09.2")
def test_other_objects_and_a_version_for_a_file_are_refused() -> None:
    with pytest.raises(InputError) as error:
        io.resolve(42)
    assert code_of(error) is ErrorCode.UNSUPPORTED_FORMAT
    with pytest.raises(InputError) as error:
        io.resolve(IRIS, version=3)
    assert code_of(error) is ErrorCode.INVALID_REFERENCE


# --- R-09.3: sources are plugins ---


class _Memory:
    scheme = "mem"

    def describe(self, ref: str) -> sources.TableInfo:
        return sources.TableInfo(source_ref=ref, columns=[], total_rows=3)

    def load(self, ref: str, **options: Any) -> sources.LoadedData:
        frame = pd.DataFrame({"a": [1, 2, 3]})
        return sources.LoadedData(
            frame, sources.SourceInfo(source_ref=ref, loader="mem", total_rows=3, loaded_rows=3)
        )


@pytest.mark.req("R-09.3")
def test_a_source_registers_by_scheme(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(_Memory(), sources.DataSource)
    sources.register_source(_Memory())
    assert io.resolve("mem://anything").info.loader == "mem"

    class Entry:
        name = "plug"

        @staticmethod
        def load() -> type:
            return type("Plugged", (_Memory,), {"scheme": "plug"})

    monkeypatch.setattr(sources, "_plugins_loaded", False)
    monkeypatch.setattr(
        sources, "entry_points", lambda group: [Entry] if group == "surveyor.sources" else []
    )
    assert io.resolve("plug://x").frame.shape == (3, 1)


@pytest.mark.req("R-09.3")
def test_an_unknown_scheme_names_the_known_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sources, "entry_points", lambda group: [])
    with pytest.raises(InputError) as error:
        io.resolve("s3://bucket/key")
    assert code_of(error) is ErrorCode.INVALID_REFERENCE
    assert error.value.details["valid"] == ["uc"]


# --- R-09.4: names ---


@pytest.mark.req("R-09.4")
@pytest.mark.parametrize(
    "ref",
    [
        "uc://main.sales",
        "uc://main.sales.orders.extra",
        "uc://main.sales.or ders",
        "uc://main.sales.1orders",
        "uc://main.sales.orders; DROP TABLE x",
        "uc://main.sales.`orders`",
        "uc://main..orders",
        "uc://main.sales.orders--",
        "uc://main.sales.ordérs",
    ],
)
def test_a_bad_table_name_is_refused_before_anything_is_sent(
    ref: str, warehouse: FakeWarehouse
) -> None:
    with pytest.raises(InputError) as error:
        io.resolve(ref)
    assert code_of(error) is ErrorCode.INVALID_REFERENCE
    assert warehouse.statements == []


@pytest.mark.req("R-09.4")
def test_names_are_quoted_in_every_statement(warehouse: FakeWarehouse) -> None:
    odd = pd.DataFrame({"a b": [1, 2], "select": [3, 4], "tick`y": [5, 6]})
    warehouse.versions["main.sales.odd"] = [odd]
    loaded = io.resolve("uc://main.sales.odd", config=settings(max_load_rows=1))
    assert list(loaded.frame.columns) == ["a b", "select", "tick`y"]
    assert all("`main`.`sales`.`odd`" in s for s in warehouse.statements)
    assert "`a b`, `select`, `tick``y`" in warehouse.statements[-1]
    assert sampling.quote("x`; DROP") == "`x``; DROP`"


# --- R-09.5: read-only ---


@pytest.mark.req("R-09.5")
def test_the_loader_only_reads(warehouse: FakeWarehouse) -> None:
    made = [
        uc.describe_statement("`a`.`b`.`c`"),
        uc.history_statement("`a`.`b`.`c`"),
        uc.count_statement("`a`.`b`.`c`", 3),
        uc.select_statement("`a`.`b`.`c`", ["`x`"], "pmod(xxhash64(0, `x`), 1000000) < 5", 3),
        uc.select_statement("`a`.`b`.`c`", []),
    ]
    builders = [name for name in vars(uc) if name.endswith("_statement")]
    assert sorted(builders) == [
        "count_statement",
        "describe_statement",
        "history_statement",
        "select_statement",
    ]  # a new kind of statement must be added to this test

    source = sources.get_source("uc")
    source.describe(TABLE)
    io.resolve(TABLE, config=settings(max_load_rows=500))
    io.resolve(TABLE, version=0, columns=["x0", "target"])
    assert len(warehouse.statements) >= 10
    for statement in made + warehouse.statements:
        assert statement.split(" ", 1)[0] in uc.READ_ONLY, statement
        assert ";" not in statement


# --- R-09.6: two backends ---


@pytest.mark.req("R-09.6")
def test_spark_is_used_when_a_session_runs_and_the_warehouse_otherwise(
    orders: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    warehouse = FakeWarehouse({"main.sales.orders": orders})
    connections: list[FakeConnection] = []

    def connect() -> FakeConnection:
        connections.append(warehouse.connect())
        return connections[-1]

    monkeypatch.setattr(uc, "connect", connect)
    session = warehouse.session()
    monkeypatch.setattr(spark, "active_session", lambda: session)
    with_spark = io.resolve(TABLE, config=settings(max_load_rows=1000))
    assert connections == []
    assert not any(s.startswith("SELECT") for s in warehouse.statements)  # read through the frame

    monkeypatch.setattr(spark, "active_session", lambda: None)
    with_sql = io.resolve(TABLE, config=settings(max_load_rows=1000))
    assert len(connections) == 1 and connections[0].closed
    pd.testing.assert_frame_equal(with_spark.frame, with_sql.frame)
    assert with_spark.info == with_sql.info


@pytest.mark.req("R-09.6")
def test_no_session_is_found_without_pyspark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # the real function
    monkeypatch.delitem(sys.modules, "pyspark.sql", raising=False)
    monkeypatch.delenv(spark.INSIDE_DATABRICKS, raising=False)
    assert spark.active_session() is None

    class Module:
        class SparkSession:
            @staticmethod
            def getActiveSession() -> str:
                return "the session"

    monkeypatch.setitem(sys.modules, "pyspark.sql", Module)  # type: ignore[arg-type]
    assert spark.active_session() == "the session"


@pytest.mark.req("R-09.6")
def test_the_warehouse_backend_names_the_missing_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_module(name: str) -> None:
        raise ImportError(name)

    monkeypatch.setattr(uc, "import_module", no_module)
    with pytest.raises(InputError) as error:
        io.resolve(TABLE)
    assert code_of(error) is ErrorCode.MISSING_EXTRA
    assert "data-surveyor[databricks]" in error.value.hint


@pytest.mark.req("R-09.6")
def test_connect_uses_the_sign_in_of_the_databricks_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class Config:
        host = "https://adb-1.2.azuredatabricks.net/"
        warehouse_id = None

        def authenticate(self) -> dict[str, str]:
            return {"Authorization": "Bearer x"}

    class Sql:
        @staticmethod
        def connect(**options: Any) -> str:
            seen.update(options)
            return "connection"

    class Core:
        pass

    Core.Config = Config  # type: ignore[attr-defined]
    monkeypatch.setattr(uc, "import_module", lambda name: Sql if name.endswith("sql") else Core)
    monkeypatch.delenv("DATABRICKS_HTTP_PATH", raising=False)
    monkeypatch.delenv("DATABRICKS_WAREHOUSE_ID", raising=False)
    with pytest.raises(InputError) as error:
        uc.connect()
    assert (
        code_of(error) is ErrorCode.CONFIG_ERROR and "DATABRICKS_WAREHOUSE_ID" in error.value.hint
    )

    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "abc123")
    assert uc.connect() == "connection"
    assert seen["server_hostname"] == "adb-1.2.azuredatabricks.net"
    assert seen["http_path"] == "/sql/1.0/warehouses/abc123"
    assert seen["credentials_provider"]()() == {"Authorization": "Bearer x"}
    assert "access_token" not in seen  # Surveyor never handles a token itself

    Config.host = ""
    with pytest.raises(InputError) as error:
        uc.connect()
    assert code_of(error) is ErrorCode.PERMISSION_DENIED


@pytest.mark.req("R-09.6")
def test_rows_are_read_without_arrow_too(orders: pd.DataFrame) -> None:
    warehouse = FakeWarehouse({"main.sales.orders": orders})
    source = uc.UnityCatalogSource(connect=lambda: FakeConnection(warehouse, arrow=False))
    loaded = source.load(TABLE, columns=None, task=TaskSpec(), max_rows=10**6, seed=0)
    pd.testing.assert_frame_equal(loaded.frame, orders, check_dtype=False)


# --- 4.5: types and versions ---


@pytest.mark.req("R-09.2")
def test_types_are_mapped_and_complex_columns_are_left_out() -> None:
    frame = pd.DataFrame(
        {
            "n": [1, 2, 3],
            "price": [decimal.Decimal("1.50"), None, decimal.Decimal("3.25")],
            "big": [decimal.Decimal("12345678901234567890.5")] * 3,
            "day": [dt.date(2026, 1, 1), dt.date(2026, 1, 2), None],
            "at": pd.to_datetime(["2026-01-01 10:00", "2026-01-02 00:00", None]).tz_localize(
                "Europe/Paris"
            ),
            "ok": pd.Series([True, False, True], dtype=object),
            "name": ["a", "b", None],
            "tags": [["x"], [], None],
            "props": [{"k": 1}] * 3,
            "raw": [b"0"] * 3,
        }
    )
    kinds = {
        "price": "decimal(10,2)",
        "big": "DECIMAL(38, 1)",
        "day": "date",
        "at": "timestamp",
        "ok": "boolean",
        "tags": "array<string>",
        "props": "map<string,int>",
        "raw": "binary",
    }
    warehouse = FakeWarehouse({"main.sales.mixed": frame}, types={"main.sales.mixed": kinds})
    source = uc.UnityCatalogSource(connect=warehouse.connect)
    loaded, info = source.load(
        "uc://main.sales.mixed", columns=None, task=TaskSpec(), max_rows=10, seed=0
    )
    assert list(loaded.columns) == ["n", "price", "big", "day", "at", "ok", "name"]
    assert loaded["price"].dtype == "float64" and np.isnan(loaded["price"][1])
    assert loaded["big"].dtype == "float64"
    assert str(loaded["day"].dtype).startswith("datetime64") and loaded["day"].isna().sum() == 1
    assert loaded["at"].dt.tz is None and loaded["at"][0] == pd.Timestamp("2026-01-01 09:00")
    assert loaded["ok"].dtype == bool
    assert pd.api.types.is_string_dtype(loaded["name"].dtype)
    left_out, precision = info.warnings
    assert "3 column(s) were not loaded" in left_out
    assert "tags (array), props (map), raw (binary)" in left_out
    assert "'big'" in precision and "15 digits" in precision and "price" not in precision
    described = source.describe("uc://main.sales.mixed")
    assert [c.name for c in described.columns if not c.loaded] == ["tags", "props", "raw"]
    # The whole survey copes with these columns.
    sources.register_source(source)
    assert surveyor.survey("uc://main.sales.mixed").dataset.n_columns == 7
    assert tables.base_type("STRUCT<a: INT>") == "struct"


@pytest.mark.req("R-09.8")
def test_the_table_version_is_recorded_and_an_older_one_can_be_read(
    orders: pd.DataFrame, warehouse: FakeWarehouse
) -> None:
    warehouse.add_version("main.sales.orders", orders.head(100))
    assert io.resolve(TABLE).info.table_version == 1
    assert len(io.resolve(TABLE).frame) == 100
    old = io.resolve(TABLE, version=0)
    assert old.info.table_version == 0 and len(old.frame) == 5000
    assert any("VERSION AS OF 0" in s for s in warehouse.statements)
    assert surveyor.survey(TABLE, table_version=0).dataset.table_version == 0
    done = cli.invoke(app, ["profile", TABLE, "--table-version", "0", "--json"])
    assert json.loads(done.stdout)["n_rows"] == 5000

    warehouse.history = False  # a view, or no right to read the history
    assert io.resolve(TABLE).info.table_version is None
    with pytest.raises(InputError):
        io.resolve(TABLE, version=-1)


@pytest.mark.req("R-09.2")
def test_a_column_choice_is_checked(warehouse: FakeWarehouse) -> None:
    assert list(io.resolve(TABLE, columns=["target", "x0"]).frame.columns) == ["x0", "target"]
    with pytest.raises(InputError) as error:
        io.resolve(TABLE, columns=["nope"])
    assert code_of(error) is ErrorCode.COLUMN_NOT_FOUND


# --- R-09.7 and 4.6: sampling ---


def with_copies(n: int = 20_000) -> pd.DataFrame:
    """A table where every row appears four times."""
    rng = np.random.default_rng(3)
    base = pd.DataFrame(
        {"customer": rng.integers(0, 2000, n // 4), "x": rng.normal(size=n // 4).round(6)}
    )
    return pd.concat([base] * 4, ignore_index=True).sample(
        frac=1, random_state=1, ignore_index=True
    )


@pytest.mark.req("R-09.7")
def test_the_plan_follows_the_table_size_and_the_task() -> None:
    names = ["customer", "x"]
    assert sampling.plan(1000, 1000, None, names) == sampling.SamplingPlan("none")
    rows = sampling.plan(4000, 1000, TaskSpec(), names)
    assert rows == sampling.SamplingPlan("hash_rows", ("customer", "x"), 250_000)
    groups = sampling.plan(4000, 1000, TaskSpec(groups=["customer"]), names)
    assert groups == sampling.SamplingPlan("hash_groups", ("customer",), 250_000)
    assert sampling.filter_expression(rows, 7) == (
        "pmod(xxhash64(7, `customer`, `x`), 1000000) < 250000"
    )
    assert sampling.filter_expression(sampling.SamplingPlan("none"), 7) is None
    assert sampling.plan(3, 1, None, names).threshold == 333_333  # floor(f x 1,000,000)


@pytest.mark.req("R-09.7")
def test_sampling_is_the_same_every_time_and_changes_with_the_seed() -> None:
    frame = with_copies()
    warehouse = FakeWarehouse({"main.sales.orders": frame})
    sources.register_source(uc.UnityCatalogSource(connect=warehouse.connect))
    first = io.resolve(TABLE, config=SurveyConfig(seed=1, connectors={"max_load_rows": 2000}))  # type: ignore[arg-type]
    again = io.resolve(TABLE, config=SurveyConfig(seed=1, connectors={"max_load_rows": 2000}))  # type: ignore[arg-type]
    other = io.resolve(TABLE, config=SurveyConfig(seed=2, connectors={"max_load_rows": 2000}))  # type: ignore[arg-type]
    pd.testing.assert_frame_equal(first.frame, again.frame)
    assert first.info == again.info
    assert not first.frame.equals(other.frame)
    assert first.info.sampling_method == "hash_rows"
    assert first.info.total_rows == 20_000 and first.info.loaded_rows == len(first.frame)
    assert first.info.sample_fraction == len(first.frame) / 20_000
    assert 0.09 <= first.info.sample_fraction <= 0.11  # within 10% of the 0.10 asked for
    assert "sample of" in first.info.warnings[0]

    one = surveyor.survey(TABLE, config={"connectors": {"max_load_rows": 2000}})
    two = surveyor.survey(TABLE, config={"connectors": {"max_load_rows": 2000}})
    assert one.dataset.fingerprint == two.dataset.fingerprint  # 4.6.6: of the loaded frame
    assert one.dataset.fingerprint != surveyor.survey(frame).dataset.fingerprint


@pytest.mark.req("R-09.7")
def test_a_sample_does_not_depend_on_the_order_of_arrival() -> None:
    frame = with_copies()
    mixed = frame.sample(frac=1, random_state=9, ignore_index=True)
    one = io.resolve(FakeSparkFrame(frame), config=settings(max_load_rows=5000))
    two = io.resolve(FakeSparkFrame(mixed), config=settings(max_load_rows=5000))
    pd.testing.assert_frame_equal(one.frame, two.frame)
    assert not one.frame.equals(
        apply_filter(frame, "pmod(xxhash64(0, `customer`, `x`), 1000000) < 250000")
    )
    whole = io.resolve(FakeSparkFrame(mixed), config=settings(max_load_rows=20_000))
    pd.testing.assert_frame_equal(whole.frame, mixed)  # unsampled data keeps its order


@pytest.mark.req("R-09.7")
def test_copies_of_a_row_stay_together() -> None:
    frame = with_copies()
    sample = io.resolve(FakeSparkFrame(frame), config=settings(max_load_rows=5000)).frame
    copies = sample.groupby(["customer", "x"]).size()
    assert set(copies) == {4}  # each row came four times, and is kept four times or not at all
    assert sample.duplicated().mean() == pytest.approx(frame.duplicated().mean(), abs=0.01)


@pytest.mark.req("R-09.7")
def test_groups_stay_whole() -> None:
    frame = with_copies()
    loaded = io.resolve(
        FakeSparkFrame(frame),
        task=TaskSpec(groups=["customer"]),
        config=settings(max_load_rows=5000),
    )
    assert loaded.info.sampling_method == "hash_groups"
    kept = set(loaded.frame["customer"])
    assert len(loaded.frame) == int(frame["customer"].isin(kept).sum())
    assert 0.15 <= len(kept) / frame["customer"].nunique() <= 0.35


@pytest.mark.req("R-09.7")
def test_the_reference_filter_is_even_over_seeds_and_sizes() -> None:
    frame = pd.DataFrame({"a": np.arange(200_000), "b": "x"})
    for seed in (0, 1, 99):
        buckets = reference_buckets(frame, ["a", "b"], seed)
        assert buckets.max() < 1_000_000
        for threshold in (50_000, 250_000, 700_000):
            share = float((buckets < threshold).mean())
            assert share == pytest.approx(threshold / 1e6, rel=0.10)
    with pytest.raises(ValueError, match="PARSE_SYNTAX_ERROR"):
        apply_filter(frame, "1 = 1")


@pytest.mark.req("R-09.10")
def test_forecasting_is_never_sampled_by_rows() -> None:
    frame = with_copies()
    task = TaskSpec(type=TaskType.FORECASTING, target="x", time="x")
    with pytest.raises(InputError) as error:
        io.resolve(FakeSparkFrame(frame), task=task, config=settings(max_load_rows=5000))
    assert code_of(error) is ErrorCode.TOO_LARGE_FOR_TASK
    assert "window" in error.value.hint and "groups" in error.value.hint

    by_series = task.model_copy(update={"groups": ["customer"]})
    loaded = io.resolve(FakeSparkFrame(frame), task=by_series, config=settings(max_load_rows=5000))
    assert loaded.info.sampling_method == "hash_groups"
    whole = io.resolve(FakeSparkFrame(frame), task=task, config=settings(max_load_rows=20_000))
    assert whole.info.sampling_method == "none" and whole.info.sample_fraction == 1.0


# --- R-09.8 and R-09.9: the report ---


@pytest.mark.req("R-09.8")
def test_the_report_says_where_the_data_came_from(
    orders: pd.DataFrame, warehouse: FakeWarehouse
) -> None:
    sampled = surveyor.survey(TABLE, task="classification", target="target", config=SMALL).dataset
    assert sampled.source_ref == TABLE and sampled.table_version == 0
    assert sampled.total_rows == 5000 and sampled.loaded_rows == sampled.n_rows < 1300
    assert sampled.sample_fraction == sampled.loaded_rows / 5000
    assert sampled.sampling_method == "hash_rows"

    whole = surveyor.survey(orders).dataset
    assert (whole.source_ref, whole.table_version) == (None, None)
    assert (whole.total_rows, whole.loaded_rows, whole.sample_fraction) == (5000, 5000, 1.0)
    assert whole.sampling_method == "none"
    assert surveyor.survey(IRIS).dataset.source_ref == "iris.csv"

    report = surveyor.survey(orders)
    assert report.schema_version == "1.5" and len(report.run_id or "") == 16
    assert report.run_id != surveyor.survey(orders).run_id
    # A report written before these fields existed still loads.
    body = report.model_dump(mode="json")
    del body["run_id"]
    for name in (
        "source_ref",
        "table_version",
        "total_rows",
        "loaded_rows",
        "sample_fraction",
        "sampling_method",
    ):
        del body["dataset"][name]
    assert surveyor.Report.model_validate(body).dataset.total_rows is None


@pytest.mark.req("R-09.9")
def test_size_checks_use_the_whole_table_when_a_sample_was_loaded() -> None:
    n = 2_000_000
    rng = np.random.default_rng(5)
    table = pd.DataFrame(
        {
            "a": rng.normal(size=n),
            "b": rng.integers(0, 50, n),
            "target": (rng.random(n) < 0.02).astype(int),  # a class with 2% of the rows
        }
    )
    only = ["quality.size", "target.balance", "target.sample_sufficiency"]
    config = {"enabled": only, "connectors": {"max_load_rows": 200_000}}
    report = surveyor.survey(
        FakeSparkFrame(table), task="classification", target="target", config=config
    )
    assert report.dataset.sample_fraction == pytest.approx(0.10, rel=0.02)
    found = {r.check_id: r for r in report.results if r.check_id in only}

    size = found["quality.size"]
    assert size.evidence["n_rows"] == n and size.evidence["loaded_rows"] == report.dataset.n_rows
    assert size.evidence["rows_per_feature"] == n / 2
    assert "2,000,000 rows" in size.summary and "sample of" in size.summary

    true_small = int(table["target"].sum())
    balance = found["target.balance"]
    assert balance.evidence["estimated"] is True
    assert balance.evidence["min_class_count"] == pytest.approx(true_small, rel=0.05)
    counts = [c["count"] for c in balance.evidence["classes"]]
    assert sum(counts) == pytest.approx(n, rel=0.001)
    assert "about" in balance.summary

    enough = found["target.sample_sufficiency"]
    assert enough.evidence["estimated"] is True
    assert enough.evidence["min_class_count"] == balance.evidence["min_class_count"]
    assert enough.evidence["epv"] == enough.evidence["min_class_count"] / 2
    versions = {name: r.check_version for name, r in found.items()}
    assert set(versions.values()) == {"1.1.0", "1.2.0"}
    assert versions["quality.size"] == "1.2.0"

    regression = surveyor.survey(
        FakeSparkFrame(table),
        task="regression",
        target="a",
        config={"enabled": ["target.sample_sufficiency"], "connectors": {"max_load_rows": 200_000}},
    )
    rows = next(r for r in regression.results if r.check_id == "target.sample_sufficiency")
    assert rows.evidence["n_rows_with_target"] == pytest.approx(n, rel=0.001)


@pytest.mark.req("R-09.9")
def test_nothing_changes_when_everything_is_loaded(
    orders: pd.DataFrame, warehouse: FakeWarehouse
) -> None:
    def results(report: surveyor.Report) -> list[dict[str, Any]]:
        return [r.model_dump(mode="json", exclude={"runtime_s"}) for r in report.results]

    in_memory = surveyor.survey(orders, task="classification", target="target")
    from_table = surveyor.survey(TABLE, task="classification", target="target")
    from_spark = surveyor.survey(FakeSparkFrame(orders), task="classification", target="target")
    assert results(in_memory) == results(from_table) == results(from_spark)
    assert in_memory.overall == from_table.overall
    assert in_memory.dataset.fingerprint == from_table.dataset.fingerprint
    for result in in_memory.results:
        assert "estimated" not in result.evidence and "loaded_rows" not in result.evidence


@pytest.mark.req("R-09.9")
def test_the_digest_says_that_the_data_is_a_sample(warehouse: FakeWarehouse) -> None:
    sampled = surveyor.survey(TABLE, task="classification", target="target", config=SMALL)
    digest = surveyor.digest(sampled)
    assert digest.total_rows == 5000 and digest.sample_fraction == sampled.dataset.sample_fraction
    assert "a sample of" in digest.to_markdown() and "estimates" in digest.to_markdown()
    assert "a sample of" not in surveyor.digest(surveyor.survey(IRIS)).to_markdown()
    from surveyor.report.html import render

    assert "(a sample of" in render(sampled) and "Table version" in render(sampled)


# --- errors, and R-09.16: nothing secret leaves ---

MARKER = "dapiSECRETMARKER0123456789"


@pytest.mark.req("R-09.16")
def test_a_token_never_reaches_a_log_a_report_or_an_error(
    orders: pd.DataFrame,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    for name in ("DATABRICKS_TOKEN", "DATABRICKS_CLIENT_SECRET"):
        monkeypatch.setenv(name, MARKER)
    warehouse = FakeWarehouse(
        {"main.sales.orders": orders, "main.hr.pay": orders}, denied=["main.hr.pay"], secret=MARKER
    )
    sources.register_source(uc.UnityCatalogSource(connect=warehouse.connect))
    caplog.set_level(logging.DEBUG, logger="surveyor")
    seen: list[str] = []

    denied = cli.invoke(app, ["-vv", "scan", "uc://main.hr.pay", "--json"])
    assert denied.exit_code == 2
    assert json.loads(denied.stdout)["error"]["code"] == "PERMISSION_DENIED"
    missing = cli.invoke(app, ["-vv", "scan", "uc://main.sales.nope"])
    assert missing.exit_code == 2 and "was not found" in missing.stderr
    good = cli.invoke(
        app,
        [
            "-vv",
            "scan",
            TABLE,
            "--task",
            "classification",
            "--target",
            "target",
            "--out",
            str(tmp_path),
            "--write-to",
            str(tmp_path / "sink"),
        ],
    )
    assert good.exit_code == 0, good.output
    for done in (denied, missing, good):
        seen += [done.stdout, done.stderr]
    seen += [p.read_text(encoding="utf-8") for p in tmp_path.glob("surveyor-report.*")]
    seen += [str(pd.read_parquet(p).to_dict()) for p in (tmp_path / "sink").rglob("*.parquet")]
    seen.append(caplog.text)
    for exc_type in (RuntimeError, ValueError):
        error = uc.translate(exc_type(f"boom {MARKER} https://adb-9.example.net"), TABLE)
        seen += [error.message, error.hint, json.dumps(error.to_dict())]
    assert len(seen) >= 12 and all(isinstance(text, str) for text in seen)
    for text in seen:
        assert MARKER not in text and "secret.example" not in text and "adb-9" not in text


@pytest.mark.req("R-09.16")
@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("[INSUFFICIENT_PERMISSIONS] no SELECT", ErrorCode.PERMISSION_DENIED),
        ("PERMISSION_DENIED: User does not have USE CATALOG", ErrorCode.PERMISSION_DENIED),
        ("401 Unauthorized: invalid access token", ErrorCode.PERMISSION_DENIED),
        ("[TABLE_OR_VIEW_NOT_FOUND] The table cannot be found", ErrorCode.INPUT_NOT_FOUND),
        ("[SCHEMA_NOT_FOUND] The schema main.x cannot be found", ErrorCode.INPUT_NOT_FOUND),
        ("socket closed", ErrorCode.INPUT_UNREADABLE),
    ],
)
def test_errors_get_a_code_and_a_next_step(message: str, code: ErrorCode) -> None:
    error = uc.translate(RuntimeError(message), TABLE)
    assert error.code is code and error.hint and error.exit_code == 2
    assert message not in error.message


@pytest.mark.req("R-09.9")
def test_the_learning_curve_of_a_sample_says_so() -> None:
    """Proposal 0019: a rising curve on a sample points at the row limit first."""
    frame, target = synth.make_tabular(n=6000, n_numeric=20, signal=0.5, seed=3)
    warehouse = FakeWarehouse({"main.sales.wide": frame})
    sources.register_source(uc.UnityCatalogSource(connect=warehouse.connect))
    only = {"enabled": ["target.learning_curve", "target.signal"]}

    def curve(config: dict[str, Any]) -> tuple[Any, Any]:
        report = surveyor.survey(
            "uc://main.sales.wide", task="classification", target=target, config=config
        )
        return report, next(r for r in report.results if r.check_id == "target.learning_curve")

    _, whole = curve(only)
    report, sample = curve({**only, "connectors": {"max_load_rows": 400}})
    assert whole.severity.value == "pass" and "sample" not in whole.summary
    assert sample.severity.value != "pass"
    assert f"measured on a sample of {report.dataset.loaded_rows} rows" in sample.summary
    assert "The table has 6000." in sample.summary
    assert sample.recommendations[0].startswith("Raise `connectors.max_load_rows`")
