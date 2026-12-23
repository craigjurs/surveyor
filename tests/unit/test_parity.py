"""Every command has a Python function with the same content (SPEC-09 R-09.21)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import surveyor
from surveyor import skills
from surveyor.cli.main import app
from tests.conftest import IRIS, cli_runner

cli = cli_runner()


def printed(*args: str) -> Any:
    done = cli.invoke(app, [*args, "--json"])
    assert done.exit_code == 0, done.output
    return json.loads(done.stdout)


def steady(report: dict[str, Any]) -> dict[str, Any]:
    """A report without the parts that differ from run to run."""
    body = {k: v for k, v in report.items() if k not in ("generated_at", "run_id")}
    body["results"] = [{**r, "runtime_s": 0.0} for r in body["results"]]
    return body


PAIRS: dict[str, tuple[tuple[str, ...], Callable[[], Any]]] = {
    "profile": (("profile", str(IRIS)), lambda: surveyor.profile_data(IRIS)),
    "profile with types": (
        ("profile", str(IRIS), "--schema-override", "species=text"),
        lambda: surveyor.profile_data(IRIS, schema={"species": "text"}),
    ),
    "tasks": (("tasks",), lambda: surveyor.tasks()),
    "checks list": (("checks", "list"), lambda: surveyor.list_checks()),
    "explain": (("explain", "target.leakage"), lambda: surveyor.explain("target.leakage")),
    "version": (("version",), lambda: surveyor.version_info()),
    "digest": (("digest", "r.json"), lambda: surveyor.digest("r.json")),
    "diff": (("diff", "r.json", "r.json"), lambda: surveyor.diff("r.json", "r.json")),
    "skills list": (("skills", "list"), lambda: skills.list_skills()),
    "skills path": (("skills", "path"), lambda: skills.SkillsPath(path=str(skills.path()))),
    "skills install": (
        ("skills", "install", "--dest", "a", "--dry-run"),
        lambda: skills.install(dest="a", dry_run=True),
    ),
    "skills instructions": (("skills", "instructions"), lambda: skills.instructions()),
}


@pytest.mark.req("R-09.21")
@pytest.mark.parametrize("name", PAIRS)
def test_command_and_function_agree(name: str, tmp_path: Path) -> None:
    surveyor.survey(IRIS).to_json("r.json")
    args, function = PAIRS[name]
    assert printed(*args) == function().model_dump(mode="json")


@pytest.mark.req("R-09.21")
def test_scan_and_survey_agree() -> None:
    from_command = printed("scan", str(IRIS), "--task", "classification", "--target", "species")
    from_python = surveyor.survey(IRIS, task="classification", target="species")
    assert steady(from_command) == steady(from_python.model_dump(mode="json"))


@pytest.mark.req("R-09.21", "R-03.6")
def test_scan_and_survey_agree_with_reference_data() -> None:
    from_command = printed("scan", str(IRIS), "--reference", str(IRIS))
    from_python = surveyor.survey(IRIS, reference=IRIS)
    assert steady(from_command) == steady(from_python.model_dump(mode="json"))
    by_id = {r["check_id"]: r for r in from_command["results"]}
    assert by_id["coverage.reference"]["score"] == 1.0
    assert by_id["coverage.reference"]["evidence"]["ooc_share"] == 0.0


@pytest.mark.req("R-09.21")
def test_schema_command_and_function_agree() -> None:
    assert printed("schema") == surveyor.report_schema()


@pytest.mark.req("R-09.21")
def test_every_command_has_a_pair() -> None:
    import typer

    def leaves(command: Any, prefix: str = "") -> list[str]:
        children = getattr(command, "commands", None)
        if not children:
            return [prefix.strip()]
        return [leaf for name, c in children.items() for leaf in leaves(c, f"{prefix} {name}")]

    commands = set(leaves(typer.main.get_command(app)))
    covered = {name for name in PAIRS if " with " not in name} | {"scan", "schema"}
    assert commands == covered
    for name in ("profile_data", "survey", "digest", "diff", "tasks", "list_checks", "explain"):
        assert callable(getattr(surveyor, name)), name
    assert callable(surveyor.version_info)
