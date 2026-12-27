"""Report tables and notebook use (SPEC-09 R-09.25 and R-09.26)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

import surveyor
from surveyor.cli.main import app
from surveyor.core.errors import ErrorCode, InputError
from surveyor.io import sinks, sources
from surveyor.io.sources import spark
from surveyor.io.sources import unity_catalog as uc
from surveyor.report.models import WORK_DIR_VARIABLE, make_run_id, work_dir
from surveyor.testing import synth
from surveyor.testing.fakes import FakeSparkFrame, FakeWarehouse
from tests.conftest import cli_runner

cli = cli_runner()


@pytest.fixture(autouse=True)
def _own_sources(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(sources, "_sources", {})
    monkeypatch.setattr(spark, "active_session", lambda: None)
    yield


@pytest.fixture(scope="module")
def clean() -> pd.DataFrame:
    return synth.make_tabular(n=400, seed=2)[0]


@pytest.fixture(scope="module")
def report(clean: pd.DataFrame) -> surveyor.Report:
    return surveyor.survey(clean, task="classification", target="target")


@pytest.fixture(scope="module")
def worse(clean: pd.DataFrame) -> surveyor.Report:
    damaged = synth.with_missing(clean, 0.4, cols=["x0", "x1"], seed=1)
    return surveyor.survey(damaged, task="classification", target="target")


# --- R-09.26: report tables ---


@pytest.mark.req("R-09.26")
def test_the_two_tables_have_the_columns_of_the_spec(report: surveyor.Report) -> None:
    runs, checks = sinks.frames(report)
    assert list(runs.columns) == [
        "run_id", "generated_at", "source_ref", "table_version", "task_type", "target",
        "overall_score", "confidence", "grade", "verdict", "n_blocking", "total_rows",
        "loaded_rows", "sample_fraction", "surveyor_version", "rubric_version", "fingerprint",
        "config_digest", "report_json",
    ]  # fmt: skip
    assert list(checks.columns) == [
        "run_id", "check_id", "check_version", "category", "title", "score", "severity",
        "confidence", "blocking", "summary", "recommendations_json", "evidence_json",
    ]  # fmt: skip
    assert len(runs) == 1 and len(checks) == len(report.results)
    assert report.run_id == make_run_id(report) and len(report.run_id) == 16


@pytest.mark.req("R-09.26")
def test_a_local_sink_holds_what_the_report_says(
    report: surveyor.Report, worse: surveyor.Report, tmp_path: Path
) -> None:
    written = report.write_to(tmp_path / "sink")
    assert isinstance(written, sinks.WriteResult)
    assert (written.run_id, written.n_checks, written.already_stored) == (report.run_id, 51, False)

    runs = pd.read_parquet(tmp_path / "sink" / "surveyor_runs")
    checks = pd.read_parquet(tmp_path / "sink" / "surveyor_checks")
    row = runs.iloc[0]
    assert row["run_id"] == report.run_id
    assert row["overall_score"] == report.overall.score
    assert row["confidence"] == report.overall.confidence
    assert (row["grade"], row["verdict"]) == (report.overall.grade, report.overall.verdict.value)
    assert (row["task_type"], row["target"]) == ("classification", "target")
    assert row["n_blocking"] == len(report.overall.blocking_failures)
    assert (row["total_rows"], row["loaded_rows"], row["sample_fraction"]) == (400, 400, 1.0)
    assert row["fingerprint"] == report.dataset.fingerprint
    assert row["generated_at"] == pd.Timestamp(report.generated_at)
    assert pd.isna(row["source_ref"]) and pd.isna(row["table_version"])
    assert surveyor.Report.model_validate_json(row["report_json"]) == report

    by_id = checks.set_index("check_id")
    for result in report.results:
        stored = by_id.loc[result.check_id]
        assert stored["run_id"] == report.run_id
        assert stored["check_version"] == result.check_version
        assert stored["severity"] == result.severity.value
        assert stored["summary"] == result.summary
        assert bool(stored["blocking"]) == result.blocking
        if result.score is None:
            assert pd.isna(stored["score"])
        else:
            assert stored["score"] == result.score
        assert json.loads(stored["recommendations_json"]) == result.recommendations
        assert json.loads(stored["evidence_json"]) == json.loads(
            json.dumps(result.model_dump(mode="json")["evidence"])
        )

    # A second run adds rows, and the same run is never stored twice.
    assert worse.write_to(tmp_path / "sink").already_stored is False
    assert report.write_to(tmp_path / "sink").already_stored is True
    assert len(pd.read_parquet(tmp_path / "sink" / "surveyor_runs")) == 2
    assert len(pd.read_parquet(tmp_path / "sink" / "surveyor_checks")) == 102


@pytest.mark.req("R-09.26")
def test_stored_runs_can_be_compared(
    report: surveyor.Report, worse: surveyor.Report, tmp_path: Path
) -> None:
    sink = str(tmp_path / "sink")
    for one in (report, worse):
        one.write_to(sink)
    assert report.run_id and worse.run_id
    from_sink = surveyor.diff(report.run_id, worse.run_id, sink=sink)
    assert from_sink == surveyor.diff(report, worse)
    assert from_sink.checks["quality.missing"].delta < 0  # type: ignore[operator]

    printed = cli.invoke(app, ["diff", report.run_id, worse.run_id, "--from", sink, "--json"])
    assert printed.exit_code == 0, printed.output
    assert json.loads(printed.stdout) == from_sink.model_dump(mode="json")
    assert (
        "quality.missing"
        in cli.invoke(app, ["diff", report.run_id, worse.run_id, "--from", sink]).stdout
    )

    with pytest.raises(InputError) as error:
        surveyor.diff("0" * 16, worse.run_id, sink=sink)
    assert error.value.code is ErrorCode.SCAN_NOT_FOUND
    with pytest.raises(InputError) as error:
        surveyor.diff("x'; DROP TABLE t; --", worse.run_id, sink=sink)
    assert error.value.code is ErrorCode.INVALID_REFERENCE


@pytest.mark.req("R-09.26")
def test_scan_writes_to_a_sink_when_asked(clean: pd.DataFrame, tmp_path: Path) -> None:
    clean.to_csv(tmp_path / "d.csv", index=False)
    args = ["scan", str(tmp_path / "d.csv"), "--task", "classification", "--target", "target",
            "--quiet", "--write-to", str(tmp_path / "sink")]  # fmt: skip
    plain = cli.invoke(app, [*args, "--out", str(tmp_path / "out")])
    assert plain.exit_code == 0, plain.output
    assert "Stored run " in plain.stdout
    as_json = cli.invoke(app, [*args, "--json"])
    assert as_json.exit_code == 0
    body = json.loads(as_json.stdout)  # still one JSON document on stdout
    assert f"Stored run {body['run_id']}" in as_json.stderr
    runs = pd.read_parquet(tmp_path / "sink" / "surveyor_runs")
    assert len(runs) == 2 and body["run_id"] in set(runs["run_id"])
    # Without the option nothing is written outside the report folder.
    cli.invoke(app, [*args[:-2], "--out", str(tmp_path / "out2")])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["d.csv", "out", "out2", "sink"]


@pytest.mark.req("R-09.26")
@pytest.mark.parametrize("backend", ["sql", "spark"])
def test_a_catalog_sink_appends_through_either_backend(
    backend: str, report: surveyor.Report, worse: surveyor.Report
) -> None:
    warehouse = FakeWarehouse()
    session = warehouse.session()
    sink = (
        sinks.UnityCatalogSink("uc://main.surveyor", connect=warehouse.connect)
        if backend == "sql"
        else sinks.UnityCatalogSink("uc://main.surveyor", session=session)
    )
    first = sink.write(report)
    assert first.runs_table == "main.surveyor.surveyor_runs" and not first.already_stored
    assert sink.write(report).already_stored
    assert not sink.write(worse).already_stored
    runs = warehouse.table("main.surveyor.surveyor_runs")
    checks = warehouse.table("main.surveyor.surveyor_checks")
    assert list(runs["run_id"]) == [report.run_id, worse.run_id]
    assert list(runs.columns) == [name for name, _ in sinks.RUNS_COLUMNS]
    assert len(checks) == 102 and list(checks.columns) == [n for n, _ in sinks.CHECKS_COLUMNS]
    assert runs["overall_score"].tolist() == [report.overall.score, worse.overall.score]
    assert surveyor.Report.model_validate_json(sink.read(report.run_id) or "") == report
    assert sink.read("f" * 16) is None

    changing = [s for s in warehouse.statements if s.split(" ", 1)[0] not in uc.READ_ONLY]
    if backend == "sql":
        assert {s.split(" ", 1)[0] for s in changing} == {"CREATE", "INSERT"}
        assert all(s.startswith(("CREATE TABLE IF NOT EXISTS", "INSERT INTO")) for s in changing)
    else:
        assert changing == [] and set(session.saved) == {
            "main.surveyor.surveyor_runs", "main.surveyor.surveyor_checks",
        }  # fmt: skip


@pytest.mark.req("R-09.26")
def test_the_sink_reference_is_checked(report: surveyor.Report, tmp_path: Path) -> None:
    for bad in ("uc://main", "uc://main.surveyor.table", "uc://main.sur veyor"):
        with pytest.raises(InputError) as error:
            report.write_to(bad)
        assert error.value.code is ErrorCode.INVALID_REFERENCE
    with pytest.raises(InputError) as error:
        report.write_to("s3://bucket/x")
    assert error.value.code is ErrorCode.INVALID_REFERENCE

    warehouse = FakeWarehouse(denied=["main.locked.surveyor_runs"])
    sink = sinks.UnityCatalogSink("uc://main.locked", session=warehouse.session())
    with pytest.raises(InputError) as error:
        sink.write(report)
    assert error.value.code is ErrorCode.PERMISSION_DENIED
    assert warehouse.secret not in error.value.message + error.value.hint

    (tmp_path / "file").write_text("x")
    with pytest.raises(InputError) as error:
        report.write_to(tmp_path / "file" / "sink")
    assert error.value.code is ErrorCode.OUTPUT_ERROR


@pytest.mark.req("R-09.26")
def test_a_report_from_an_older_version_can_be_stored(report: surveyor.Report) -> None:
    old = report.model_copy(update={"run_id": None})
    assert sinks.run_row(old)["run_id"] == report.run_id
    assert {row["run_id"] for row in sinks.check_rows(old)} == {report.run_id}


# --- R-09.25: notebooks ---


@pytest.mark.req("R-09.25")
def test_a_report_shows_itself_in_a_notebook(report: surveyor.Report) -> None:
    from surveyor.report.html import render

    shown = report._repr_html_()
    assert shown.startswith("<iframe srcdoc=") and shown.endswith("</iframe>")
    import html
    import re

    inner = html.unescape(re.search(r'srcdoc="([^"]*)"', shown).group(1))  # type: ignore[union-attr]
    assert inner == render(report)  # the whole self-contained report, unchanged


@pytest.mark.req("R-09.25")
def test_the_working_folder(
    report: surveyor.Report, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv(WORK_DIR_VARIABLE, raising=False)
    assert work_dir() == Path("surveyor-work")
    assert report.to_json() == Path("surveyor-work/surveyor-report.json")
    assert report.to_html() == Path("surveyor-work/surveyor-report.html")
    monkeypatch.setenv(WORK_DIR_VARIABLE, str(tmp_path / "elsewhere"))
    assert report.to_json() == tmp_path / "elsewhere" / "surveyor-report.json"
    assert surveyor.digest(report.to_json()).verdict == report.overall.verdict.value


@pytest.mark.req("R-09.25")
def test_the_whole_flow_runs_from_python_alone(
    clean: pd.DataFrame, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """What 4.4 shows in notebook cells: install the skills, survey a table and a Spark
    DataFrame, look at the report, and store it. No command line is used."""
    warehouse = FakeWarehouse({"main.sales.orders": clean})
    session = warehouse.session()
    monkeypatch.setattr(spark, "active_session", lambda: session)
    installed = surveyor.skills.install(dest=tmp_path / "skills")
    assert len(installed.skills) == 3

    report = surveyor.survey("uc://main.sales.orders", task="classification", target="target")
    assert report.dataset.source_ref == "uc://main.sales.orders"
    assert "<iframe" in report._repr_html_()
    stored = report.write_to("uc://main.surveyor")
    assert stored.runs_table == "main.surveyor.surveyor_runs"
    assert len(warehouse.table("main.surveyor.surveyor_checks")) == 51

    from_frame = surveyor.survey(FakeSparkFrame(clean), task="classification", target="target")
    assert from_frame.dataset.fingerprint == report.dataset.fingerprint
    assert surveyor.digest(from_frame).verdict == surveyor.digest(report).verdict
