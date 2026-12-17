from __future__ import annotations

import json
from pathlib import Path

import pytest

from surveyor.cli.main import app
from surveyor.report.json_io import load_report
from tests.conftest import cli_runner, make_check

cli = cli_runner()


@pytest.mark.req("R-00.25")
def test_scan_writes_both_reports(iris_path: Path, tmp_path: Path) -> None:
    done = cli.invoke(app, ["scan", str(iris_path)])
    assert done.exit_code == 0, done.output
    report = load_report(tmp_path / "surveyor-report.json")
    assert [r.check_id for r in report.results] == ["meta.row_count"]
    assert "Number of rows" in (tmp_path / "surveyor-report.html").read_text(encoding="utf-8")
    assert "NO-GO" in done.stdout


@pytest.mark.req("R-00.25")
def test_scan_options(iris_path: Path, tmp_path: Path) -> None:
    out = tmp_path / "new" / "folder"
    args = ["scan", str(iris_path), "--out", str(out), "--format", "json", "--seed", "7"]
    assert cli.invoke(app, args).exit_code == 0
    assert [p.name for p in out.iterdir()] == ["surveyor-report.json"]
    assert load_report(out / "surveyor-report.json").seed == 7
    (tmp_path / "c.toml").write_text('seed = 3\n[report]\nformats = ["html"]\n')
    assert cli.invoke(app, ["scan", str(iris_path), "--config", "c.toml"]).exit_code == 0
    assert not (tmp_path / "surveyor-report.json").exists()


@pytest.mark.req("R-00.26")
def test_checks_list() -> None:
    make_check()
    lines = cli.invoke(app, ["checks", "list"]).stdout.splitlines()
    assert lines[0].split() == ["ID", "VERSION", "CATEGORY", "APPLIES", "TO"]
    assert lines[1].split() == ["meta.row_count", "1.0.0", "quality", "any"]
    assert lines[2].split() == ["quality.fake", "1.0.0", "quality", "any"]


@pytest.mark.req("R-00.27")
def test_explain() -> None:
    done = cli.invoke(app, ["explain", "meta.row_count"])
    assert done.exit_code == 0
    for text in ("What it measures", "restaurant", "good_rows = 1000"):
        assert text in done.stdout


@pytest.mark.req("R-00.28")
def test_exit_codes(iris_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def code(*args: str) -> int:
        return cli.invoke(app, list(args)).exit_code

    iris = str(iris_path)
    assert code("scan", iris) == 0
    assert code("scan", iris, "--fail-under", "0.1") == 0
    assert code("scan", iris, "--fail-under", "0.5") == 1
    assert code("scan", "gone.csv") == 2
    assert code("scan") == 2
    assert code("scan", iris, "--wrong") == 2
    assert code("scan", iris, "--format", "pdf") == 2
    assert code("scan", iris, "--config", "gone.toml") == 2
    assert code("explain", "quality.gone") == 2
    (tmp_path / "file").write_text("")
    assert code("scan", iris, "--out", "file") == 2
    (tmp_path / "off.toml").write_text('disabled = ["meta.row_count"]')
    assert code("scan", iris, "--config", "off.toml") == 0
    assert code("scan", iris, "--config", "off.toml", "--fail-under", "0.1") == 1

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("cell value ".upper())

    monkeypatch.setattr("surveyor.cli.main.run_survey", broken)
    done = cli.invoke(app, ["-vv", "scan", iris])
    assert done.exit_code == 3
    assert "RuntimeError" in done.stderr
    assert "CELL VALUE" not in done.output + done.stderr


def test_help_and_no_arguments() -> None:
    assert cli.invoke(app, ["--help"]).exit_code == 0
    assert "scan" in cli.invoke(app, []).output


def test_progress_goes_to_stderr(iris_path: Path) -> None:
    noisy = cli.invoke(app, ["scan", str(iris_path)])
    assert "Running meta.row_count" in noisy.stderr
    assert "Running" not in noisy.stdout
    assert cli.invoke(app, ["scan", str(iris_path), "--quiet"]).stderr == ""


def test_human_output_of_the_other_commands() -> None:
    assert "required: target, time, horizon" in cli.invoke(app, ["tasks"]).stdout
    assert "Report schema 1.0" in cli.invoke(app, ["schema"]).stdout
    assert cli.invoke(app, ["version"]).stdout.startswith("surveyor 0.0.1 (rubric")


def test_json_error_document_is_valid_for_bad_config(iris_path: Path, tmp_path: Path) -> None:
    (tmp_path / "surveyor.toml").write_text("sead = 1")
    done = cli.invoke(app, ["scan", str(iris_path), "--json"])
    assert json.loads(done.stdout)["error"]["code"] == "CONFIG_ERROR"
