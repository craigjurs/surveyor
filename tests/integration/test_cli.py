from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from surveyor import profile_data, survey
from surveyor.cli.main import app
from surveyor.report.json_io import load_report
from tests.conftest import cli_runner, make_check

cli = cli_runner()

QUALITY = [
    "quality.balance",
    "quality.cardinality",
    "quality.constant",
    "quality.duplicates",
    "quality.missing",
    "quality.outliers",
    "quality.size",
    "quality.types",
]
COVERAGE = [
    "coverage.categorical",
    "coverage.density",
    "coverage.discrepancy",
    "coverage.holes",
    "coverage.pairwise",
    "coverage.reference",
    "coverage.stratified",
]
INFORMATION = ["info.noise_floor", "info.spectrum"]  # those that run without a task


@pytest.mark.req("R-00.25")
def test_scan_writes_both_reports(iris_path: Path, tmp_path: Path) -> None:
    done = cli.invoke(app, ["scan", str(iris_path)])
    assert done.exit_code == 0, done.output
    report = load_report(tmp_path / "surveyor-report.json")
    assert [r.check_id for r in report.results if r.category == "quality"] == QUALITY
    coverage = [r.check_id for r in report.results if r.category == "coverage"]
    assert coverage == [*COVERAGE, "coverage.text_diversity", "coverage.text_queries"]
    ran = [
        r.check_id for r in report.results if r.category == "information" and not r.skipped_reason
    ]
    assert ran == INFORMATION
    others = [r for r in report.results if r.check_id not in QUALITY + COVERAGE + INFORMATION]
    assert {r.skipped_reason for r in others} == {"does not apply to task 'any'"}
    assert "34 more for other tasks" in done.stdout
    assert "target.signal" not in done.stdout
    assert "Number of rows" in (tmp_path / "surveyor-report.html").read_text(encoding="utf-8")
    # Iris has a real gap between one species and the other two, and coverage.holes finds it.
    assert done.stdout.startswith("CAUTION ")
    assert "Not GO, because of a very low score in coverage.holes." in done.stdout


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
    quality = [line.split() for line in lines[1:10]]
    assert [(row[0], *row[2:]) for row in quality] == [
        (check_id, "quality", "any") for check_id in sorted([*QUALITY, "quality.fake"])
    ]
    assert {row[0]: row[1] for row in quality}["quality.outliers"] == "3.0.1"
    assert lines[10].split() == ["target.balance", "1.1.0", "target", "classification"]


@pytest.mark.req("R-00.27")
def test_explain() -> None:
    done = cli.invoke(app, ["explain", "quality.duplicates"])
    assert done.exit_code == 0
    for text in ("What it measures", "rumour", "good_rate = 0.01"):
        assert text in done.stdout


@pytest.mark.req("R-00.28")
def test_exit_codes(iris_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def code(*args: str) -> int:
        return cli.invoke(app, list(args)).exit_code

    iris = str(iris_path)
    assert code("scan", iris) == 0
    assert code("scan", iris, "--fail-under", "0.1") == 0
    assert code("scan", iris, "--fail-under", "0.99") == 1
    assert code("scan", "gone.csv") == 2
    assert code("scan") == 2
    assert code("scan", iris, "--wrong") == 2
    assert code("scan", iris, "--format", "pdf") == 2
    assert code("scan", iris, "--config", "gone.toml") == 2
    assert code("explain", "quality.gone") == 2
    (tmp_path / "file").write_text("")
    assert code("scan", iris, "--out", "file") == 2
    (tmp_path / "off.toml").write_text(f"disabled = {json.dumps(QUALITY + COVERAGE + INFORMATION)}")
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
    assert "Running quality.size" in noisy.stderr
    assert "Running" not in noisy.stdout
    assert cli.invoke(app, ["scan", str(iris_path), "--quiet"]).stderr == ""


def test_human_output_of_the_other_commands() -> None:
    assert "required: target, time, horizon" in cli.invoke(app, ["tasks"]).stdout
    assert "Report schema 1.6" in cli.invoke(app, ["schema"]).stdout
    assert cli.invoke(app, ["version"]).stdout.startswith("surveyor 0.5.0 (rubric")


def test_json_error_document_is_valid_for_bad_config(iris_path: Path, tmp_path: Path) -> None:
    (tmp_path / "surveyor.toml").write_text("sead = 1")
    done = cli.invoke(app, ["scan", str(iris_path), "--json"])
    assert json.loads(done.stdout)["error"]["code"] == "CONFIG_ERROR"


@pytest.mark.req("R-01.11")
def test_profile_matches_the_python_function(tmp_path: Path) -> None:
    path = tmp_path / "d.csv"
    path.write_text(
        "a=b,zip,note,note\n" + "".join(f"{i / 7},0213{i % 10},x,y\n" for i in range(60))
    )
    args = ["profile", str(path), "--schema-override", "a=b=text", "--schema-override"]
    done = cli.invoke(app, [*args, "zip=identifier", "--json"])
    assert done.exit_code == 0, done.output
    expected = profile_data(path, schema={"a=b": "text", "zip": "identifier"})
    assert json.loads(done.stdout) == expected.model_dump(mode="json")
    assert [c.overridden for c in expected.columns] == [True, True, False, False]

    text = cli.invoke(app, [*args, "zip=identifier"]).stdout
    for part in ("60 rows, 4 columns (csv, utf-8)", "identifier*", "set by you", "Warning: "):
        assert part in text


@pytest.mark.req("R-01.5", "R-01.11")
@pytest.mark.parametrize("override", ["a", "=text", "a=", "a=colour", "gone=text"])
def test_bad_schema_overrides(tmp_path: Path, override: str) -> None:
    (tmp_path / "d.csv").write_text("a\n1\n")
    args = ["profile", "d.csv", "--schema-override", override]
    assert cli.invoke(app, args).exit_code == 2


@pytest.mark.req("R-01.3")
def test_scan_shows_loading_warnings(tmp_path: Path) -> None:
    path = tmp_path / "d.csv"
    path.write_text("a,a\n" + "1,2\n" * 40)
    assert "Warning: " in cli.invoke(app, ["scan", str(path)]).stdout
    html = (tmp_path / "surveyor-report.html").read_text(encoding="utf-8")
    assert "a__2" in html
    assert "Warning: " in html


@pytest.mark.req("R-02.8")
def test_scan_with_a_task(iris_path: Path, tmp_path: Path) -> None:
    args = ["scan", str(iris_path), "--task", "classification", "--target", "species"]
    done = cli.invoke(app, [*args, "--quiet"])
    assert done.exit_code == 0, done.output
    report = load_report(tmp_path / "surveyor-report.json")
    assert (report.task.type.value, report.task.target) == ("classification", "species")
    assert report.task.subtype == "multiclass"
    scored = {r.check_id for r in report.results if r.score is not None}
    assert {"target.signal", "target.leakage", "target.balance"} <= scored
    same = survey(iris_path, task="classification", target="species")
    assert [r.evidence for r in same.results] == [r.evidence for r in report.results]
    assert "predicting species" in (tmp_path / "surveyor-report.html").read_text(encoding="utf-8")
    missing = cli.invoke(app, args[:4])
    assert missing.exit_code == 2
    assert "--target" in missing.stderr


@pytest.mark.req("R-02.4", "R-02.8")
def test_the_other_task_options(tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {
            "day": pd.date_range("2026-01-01", periods=60).astype(str),
            "shop": [f"s{i % 6}" for i in range(60)],
            "x": [i % 7 for i in range(60)],
            "open": ["yes", "no"] * 30,
        }
    )
    frame.to_csv(tmp_path / "d.csv", index=False)
    (tmp_path / "r.toml").write_text(
        'rubric_version = "mine"\n[tasks.classification.categories]\ntarget = 1.0\n'
    )
    args = ["scan", "d.csv", "--task", "classification", "--target", "open", "--time", "day"]
    args += ["--groups", "shop", "--positive-label", "yes", "--rubric", "r.toml", "--json"]
    document = json.loads(cli.invoke(app, args).stdout)
    task = document["task"]
    assert (task["time"], task["groups"], task["positive_label"]) == ("day", ["shop"], "yes")
    assert document["rubric_version"] == "mine"


def test_a_very_low_check_is_named(tmp_path: Path) -> None:
    make_check(lambda self, ctx: self.result(score=0.0, summary="bad", evidence={}))
    frame = pd.DataFrame({"x": np.random.default_rng(0).normal(size=3000)})
    frame.to_csv(tmp_path / "d.csv", index=False)
    done = cli.invoke(app, ["scan", "d.csv", "--quiet"])
    assert done.stdout.startswith("CAUTION")
    assert "Not GO, because of a very low score in quality.fake." in done.stdout
    assert "Not GO" in (tmp_path / "surveyor-report.html").read_text(encoding="utf-8")


@pytest.mark.req("R-02.8")
def test_checked_columns_on_the_command_line(tmp_path: Path) -> None:
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 400)
    frame = pd.DataFrame(
        {"strong one": y + rng.normal(0, 0.28, 400), "weak": rng.normal(size=400), "y": y}
    )
    frame.to_csv(tmp_path / "d.csv", index=False)
    args = ["scan", "d.csv", "--task", "classification", "--target", "y", "--json"]

    def leakage(*more: str) -> dict[str, Any]:
        results = json.loads(cli.invoke(app, [*args, *more]).stdout)["results"]
        return next(r for r in results if r["check_id"] == "target.leakage")

    assert leakage()["evidence"]["n_suspect"] == 1
    checked = leakage("--checked-columns", "strong one, weak")
    assert (checked["evidence"]["n_suspect"], checked["evidence"]["n_checked"]) == (0, 1)
    assert checked["score"] == 1.0
    gone = cli.invoke(app, [*args, "--checked-columns", "nope"])
    assert gone.exit_code == 2
    assert json.loads(gone.stdout)["error"]["code"] == "COLUMN_NOT_FOUND"
