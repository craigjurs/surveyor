"""Every command with ``--json`` writes one JSON document to stdout (SPEC-00 4.14)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from surveyor.cli.main import app
from surveyor.core.errors import ErrorCode
from surveyor.report.models import report_schema
from tests.conftest import EXPLANATION, IRIS, cli_runner, make_check

cli = cli_runner()


def call(*args: str, exit_code: int = 0) -> Any:
    done = cli.invoke(app, [*args, "--json"])
    assert done.exit_code == exit_code, done.output
    for line in filter(None, done.stderr.splitlines()):
        assert line not in done.stdout
    return json.loads(done.stdout)


@pytest.mark.req("R-00.32")
@pytest.mark.parametrize(
    "args",
    [
        ("scan", str(IRIS)),
        ("-vv", "scan", str(IRIS)),
        ("checks", "list"),
        ("explain", "quality.size"),
        ("profile", str(IRIS)),
        ("tasks",),
        ("schema",),
        ("version",),
    ],
)
def test_one_json_document(args: tuple[str, ...]) -> None:
    make_check(lambda self, ctx: 1 / 0)  # logs a warning and a trace
    assert isinstance(call(*args), dict)


@pytest.mark.req("R-00.32")
def test_every_command_takes_json() -> None:
    import typer

    def leaves(command: Any) -> list[Any]:
        children = getattr(command, "commands", None)
        return [leaf for c in children.values() for leaf in leaves(c)] if children else [command]

    commands = leaves(typer.main.get_command(app))
    assert len(commands) == 13
    for command in commands:
        assert any("--json" in p.opts for p in command.params), command.name


@pytest.mark.req("R-00.32", "R-00.33")
def test_installed_command_keeps_the_streams_apart(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "surveyor.cli.main", "scan", str(IRIS), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    jsonschema.validate(json.loads(done.stdout), report_schema())
    assert "Running quality.size" in done.stderr


@pytest.mark.req("R-00.33")
def test_scan_json_writes_files_only_when_asked(tmp_path: Path) -> None:
    body = call("scan", str(IRIS))
    assert list(tmp_path.iterdir()) == []
    call("scan", str(IRIS), "--out", "o")
    assert {p.name for p in (tmp_path / "o").iterdir()} == {
        "surveyor-report.json",
        "surveyor-report.html",
    }
    on_disk = json.loads((tmp_path / "o" / "surveyor-report.json").read_text(encoding="utf-8"))
    assert on_disk["dataset"] == body["dataset"]
    call("scan", str(IRIS), "--format", "html")
    assert (tmp_path / "surveyor-report.html").exists()
    assert cli.invoke(app, ["scan", str(IRIS), "--json", "--quiet"]).stderr == ""


@pytest.mark.req("R-00.33", "R-00.28")
def test_fail_under_still_prints_the_report() -> None:
    assert call("scan", str(IRIS), "--fail-under", "0.99", exit_code=1)["overall"]["grade"] == "B"


@pytest.mark.req("R-00.34")
@pytest.mark.parametrize(
    ("args", "code"),
    [
        (("scan", "gone.csv"), "INPUT_NOT_FOUND"),
        (("scan", "data.xyz"), "UNSUPPORTED_FORMAT"),
        (("scan", str(IRIS), "--config", "gone.toml"), "CONFIG_ERROR"),
        (("explain", "quality.gone"), "UNKNOWN_CHECK"),
        (("scan",), "USAGE"),
        (("scan", str(IRIS), "--wrong"), "USAGE"),
        (("scan", str(IRIS), "--fail-under", "7"), "USAGE"),
        (("fly",), "USAGE"),
    ],
)
def test_errors(args: tuple[str, ...], code: str, tmp_path: Path) -> None:
    (tmp_path / "data.xyz").write_text("x")
    body = call(*args, exit_code=2)
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "hint", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["hint"].endswith((".", "?"))


@pytest.mark.req("R-00.34")
def test_internal_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("surveyor.cli.main.run_survey", lambda *a, **k: 1 / 0)
    assert call("scan", str(IRIS), exit_code=3)["error"]["code"] == "INTERNAL"


@pytest.mark.req("R-00.34")
def test_codes_in_the_spec_exist() -> None:
    named = {"INPUT_NOT_FOUND", "UNSUPPORTED_FORMAT", "MISSING_EXTRA", "TARGET_NOT_FOUND"}
    named |= {"INVALID_TASK", "CONFIG_ERROR", "INTERNAL", "INVALID_REFERENCE", "BUSY"}
    named |= {"SOURCE_NOT_ALLOWED", "PERMISSION_DENIED", "TOO_LARGE_FOR_TASK", "SCAN_NOT_FOUND"}
    assert named <= {code.value for code in ErrorCode}


@pytest.mark.req("R-00.35")
def test_check_descriptions() -> None:
    make_check(investigate=("play",), blocking=True, config_defaults={"good": 0.1})
    checks = {c["id"]: c for c in call("checks", "list")["checks"]}
    fake = checks["quality.fake"]
    assert fake == {
        "id": "quality.fake",
        "version": "1.0.0",
        "category": "quality",
        "title": "Fake",
        "applies_to": ["any"],
        "requires": [],
        "blocking": True,
        "explanation": EXPLANATION.model_dump(),
        "investigate": ["play"],
        "config": {"good": 0.1},
    }
    assert call("explain", "quality.fake") == fake
    assert checks["quality.duplicates"]["config"] == {"good_rate": 0.01, "bad_rate": 0.20}


@pytest.mark.req("R-00.36")
def test_tasks() -> None:
    tasks = {t["type"]: t for t in call("tasks")["tasks"]}
    assert list(tasks) == [
        "any",
        "classification",
        "regression",
        "clustering",
        "representation",
        "forecasting",
        "finetune",
        "rag",
    ]
    for task in tasks.values():
        assert set(task) == {"type", "description", "required", "optional", "category_weights"}
        assert task["description"]
        assert sum(task["category_weights"].values()) == pytest.approx(1.0)
    assert tasks["classification"]["category_weights"]["target"] == 0.35
    assert tasks["forecasting"]["required"] == ["target", "time", "horizon"]


@pytest.mark.req("R-00.37")
def test_schema_and_version() -> None:
    assert call("schema") == report_schema()
    assert call("version") == {
        "surveyor_version": "0.2.1",
        "rubric_version": "1.2.0",
        "report_schema_version": "1.4",
    }
