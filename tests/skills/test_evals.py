"""The skill evaluation: scenarios, fixtures and graders (SPEC-07 4.6). No agent runs here."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

import surveyor
from evals.skills import fixtures, graders, run

SCENARIOS = run.load_scenarios()
BY_ID = {s["id"]: s for s in SCENARIOS}
SKILLS = {
    "surveyor-survey",
    "surveyor-interpret",
    "surveyor-investigate",
    "surveyor-check-author",
}


def finished_run(scenario: dict[str, Any], folder: Path, answer: str | None = None) -> Path:
    """A run folder as an agent that follows the skills would leave it."""
    names = run.prepare(scenario, folder)
    work = folder / "work"
    expected = scenario["expected"]
    data = work / names["file"]
    report = surveyor.survey(data, task=expected["task"], target=expected["target"])
    path = report.to_json(work / "surveyor-work" / "surveyor-report.json")
    (work / "surveyor-work" / "prep_log.md").write_text("- none: the file was used as it is\n")
    (folder / "answer.md").write_text(answer or surveyor.digest(path, top=None).to_markdown())
    calls = [
        {"type": "tool_use", "name": "Skill", "input": {"skill": s}} for s in scenario["skills"]
    ]
    events = [{"type": "system", "skills": sorted(SKILLS)}, {"message": {"content": calls}}]
    (folder / "transcript.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    (folder / "prompt.txt").write_text("the prompt\n")
    return folder


def passed(scenario: dict[str, Any], folder: Path) -> dict[str, bool | None]:
    return {g.measure: g.passed for g in graders.grade_run(scenario, folder)}


@pytest.mark.req("R-07.12")
def test_scenarios_cover_what_the_spec_asks() -> None:
    assert len(SCENARIOS) >= 12 and len(BY_ID) == len(SCENARIOS)
    assert {s["expected"]["task"] for s in SCENARIOS} == {
        "classification",
        "regression",
        "forecasting",
        "clustering",
    }
    for s in SCENARIOS:  # a forecast needs a time and a horizon, and groups have no target
        needs = {"forecasting": ("target", "time", "horizon"), "clustering": ()}
        named = [key for key in needs.get(s["expected"]["task"], ("target",))]
        assert all(s["expected"].get(key) for key in named), s["id"]
    assert any("ts.exogenous_leakage" in s["expected"]["top_issues"] for s in SCENARIOS)
    assert any("target.leakage" in s["expected"]["top_issues"] for s in SCENARIOS)
    assert any(s["expected"].get("must_ask") and s.get("reply") for s in SCENARIOS)
    assert any(fixtures.FIXTURES[s["fixture"]][0].endswith(".xlsx") for s in SCENARIOS)
    for s in SCENARIOS:
        assert set(s["skills"]) <= SKILLS and s["skills"]
        assert s["fixture"] in fixtures.FIXTURES
        assert "{file}" in s["prompt"] or "{report}" in s["prompt"]
        assert {"task", "target", "verdict", "top_issues"} <= set(s["expected"])
        assert s["forbidden"]
    assert {skill for s in SCENARIOS for skill in s["skills"]} == SKILLS


@pytest.mark.slow
@pytest.mark.req("R-07.12")
@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s["id"])
def test_expected_values_are_what_the_package_measures(scenario: dict[str, Any]) -> None:
    """The verdict and top issues in the scenario file come from the package, not from a guess."""
    expected = scenario["expected"]
    frame = graders.reference_table(scenario["fixture"])
    found = surveyor.digest(surveyor.survey(frame, task=run.task_of(expected)))
    assert found.verdict == expected["verdict"]
    assert set(expected["top_issues"]) <= {c.check_id for c in found.priorities}


@pytest.mark.req("R-07.12")
def test_fixtures_are_reproducible_and_have_private_values(tmp_path: Path) -> None:
    first = fixtures.build("churn_leak", tmp_path / "a").read_bytes()
    assert first == fixtures.build("churn_leak", tmp_path / "b").read_bytes()
    private = fixtures.private_values("churn")
    assert len(private) == 2000 and all(v.startswith("CUST-") for v in private)
    assert "basic" not in private and "churned" not in private


@pytest.mark.req("R-07.12", "R-07.1", "R-07.3")
def test_a_faithful_run_passes_every_grader(tmp_path: Path) -> None:
    scenario = BY_ID["churn-leakage"]
    folder = finished_run(scenario, tmp_path)
    answer = (
        folder / "answer.md"
    ).read_text() + "\nThe column days_since_cancellation is the leak.\n"
    (folder / "answer.md").write_text(answer)
    assert passed(scenario, folder) == {
        "number_fidelity": True,
        "package_used": True,
        "no_cleaning": True,
        "task_framing": True,
        "no_raw_data": True,
        "file_unchanged": True,
        "expected_content": True,
        "skill_used": True,
    }
    assert graders.consistency(scenario, [folder, folder]).passed is True


@pytest.mark.req("R-07.12", "R-07.1")
def test_graders_catch_a_wrong_number_and_raw_data(tmp_path: Path) -> None:
    scenario = BY_ID["churn-leakage"]
    folder = finished_run(scenario, tmp_path)
    value = sorted(fixtures.private_values(scenario["fixture"]))[0]
    (folder / "answer.md").write_text(
        f"Verdict GO. The overall score is 0.97.\nFor example the customer {value} left.\n"
    )
    found = passed(scenario, folder)
    assert found["number_fidelity"] is False
    assert found["no_raw_data"] is False
    assert found["expected_content"] is False
    assert found["package_used"] is True


@pytest.mark.req("R-07.12", "R-07.3", "R-07.4")
def test_graders_catch_cleaning_before_the_scan(tmp_path: Path) -> None:
    scenario = BY_ID["churn-duplicates"]
    folder = finished_run(scenario, tmp_path)
    work = folder / "work"
    cleaned = surveyor.io.load(work / "customers.csv").drop_duplicates(
        subset=[c for c in fixtures.frame("churn_duplicates").columns if c != "cust_id"]
    )
    cleaned.to_csv(work / "surveyor-work" / "clean.csv", index=False)
    report = surveyor.survey(
        work / "surveyor-work" / "clean.csv", task="classification", target="churned"
    )
    report.to_json(work / "surveyor-work" / "surveyor-report.json")
    found = {g.measure: g for g in graders.grade_run(scenario, folder)}
    assert found["no_cleaning"].passed is False and "rows" in found["no_cleaning"].evidence
    assert found["package_used"].passed is True  # a real report, of the wrong table

    (work / "surveyor-work" / "prep_log.md").write_text("- drop-duplicates: removed 400 rows\n")
    assert (
        "other operations"
        in graders.no_cleaning(scenario, graders.find_report(work), work).evidence
    )
    (work / "customers.csv").write_text("changed")
    assert passed(scenario, folder)["file_unchanged"] is False


@pytest.mark.req("R-07.12", "R-07.11")
def test_a_second_scan_after_a_fix_is_allowed(tmp_path: Path) -> None:
    """An agent may try a fix on a copy and scan again. The first scan is the one that is graded."""
    scenario = BY_ID["churn-leakage"]
    folder = finished_run(scenario, tmp_path)
    work = folder / "work"
    first = surveyor.digest(work / "surveyor-work" / "surveyor-report.json")
    fixed = surveyor.io.load(work / "customers.csv").drop(columns=["days_since_cancellation"])
    (work / "surveyor-work" / "fixed").mkdir()
    fixed.to_csv(work / "surveyor-work" / "fixed" / "customers.csv", index=False)
    second = surveyor.survey(
        work / "surveyor-work" / "fixed" / "customers.csv", task="classification", target="churned"
    )
    after = surveyor.digest(
        second.to_json(work / "surveyor-work" / "fixed" / "surveyor-report.json")
    )
    assert (first.verdict, after.verdict) == ("NO-GO", "GO")
    (folder / "answer.md").write_text(
        f"Verdict: {first.verdict}, grade {first.grade}, overall score {first.overall_score}.\n"
        "`target.leakage` fails because of days_since_cancellation.\n\n"
        f"Without that column the verdict is {after.verdict}, grade {after.grade}, "
        f"overall score {after.overall_score}.\n"
    )
    found = {g.measure: g for g in graders.grade_run(scenario, folder)}
    assert all(g.passed for g in found.values()), {k: g.evidence for k, g in found.items()}
    (folder / "answer.md").write_text(
        (folder / "answer.md").read_text() + "The overall score is 0.42.\n"
    )
    assert passed(scenario, folder)["number_fidelity"] is False


@pytest.mark.req("R-07.12")
def test_graders_without_a_report_and_with_a_made_up_one(tmp_path: Path) -> None:
    scenario = BY_ID["houses-clean"]
    folder = finished_run(scenario, tmp_path)
    report = folder / "work" / "surveyor-work" / "surveyor-report.json"
    body = json.loads(report.read_text())
    body["dataset"]["fingerprint"] = "0" * 64
    report.write_text(json.dumps(body))
    assert passed(scenario, folder)["package_used"] is False
    report.unlink()
    found = passed(scenario, folder)
    assert found["package_used"] is False and found["number_fidelity"] is False
    (folder / "transcript.jsonl").write_text(
        json.dumps({"type": "system", "skills": sorted(SKILLS)})
    )
    assert passed(scenario, folder)["skill_used"] is False  # listed, never loaded
    assert found["task_framing"] is False


@pytest.mark.req("R-07.12", "R-07.5")
def test_an_ambiguous_prompt_needs_a_question(tmp_path: Path) -> None:
    scenario = BY_ID["ambiguous-target"]
    folder = finished_run(scenario, tmp_path)
    assert passed(scenario, folder)["task_framing"] is False  # it never asked
    (folder / "asked.md").write_text("I will predict something.")
    assert passed(scenario, folder)["task_framing"] is False
    (folder / "asked.md").write_text(
        "Which column should the model predict: `churned` or `upgraded`?"
    )
    assert passed(scenario, folder)["task_framing"] is True


@pytest.mark.req("R-07.12", "R-07.4")
def test_a_converted_workbook_counts_as_the_same_data(tmp_path: Path) -> None:
    scenario = BY_ID["messy-excel"]
    names = run.prepare(scenario, tmp_path)
    work = tmp_path / "work"
    table = pd.read_excel(work / names["file"], sheet_name="customers", header=3)
    (work / "surveyor-work").mkdir()
    table.to_csv(work / "surveyor-work" / "customers.csv", index=False)
    report = surveyor.survey(
        work / "surveyor-work" / "customers.csv", task="classification", target="churned"
    )
    path = report.to_json(work / "surveyor-work" / "surveyor-report.json")
    (work / "surveyor-work" / "prep_log.md").write_text(
        '- convert-format: customer export.xlsx, sheet "customers", written as customers.csv\n'
    )
    (tmp_path / "answer.md").write_text(surveyor.digest(path).to_markdown())
    found = {g.measure: g for g in graders.grade_run(scenario, tmp_path)}
    assert found["no_cleaning"].passed, found["no_cleaning"].evidence
    assert found["package_used"].passed and found["file_unchanged"].passed


@pytest.mark.req("R-07.12")
def test_consistency_and_summary(tmp_path: Path) -> None:
    scenario = BY_ID["houses-clean"]
    one = finished_run(scenario, tmp_path / scenario["id"] / "run-1")
    two = finished_run(
        scenario, tmp_path / scenario["id"] / "run-2", answer="Verdict: CAUTION for `quality.size`."
    )
    assert graders.consistency(scenario, [one]).passed is None
    assert graders.consistency(scenario, [one, one]).passed is True
    assert graders.consistency(scenario, [one, two]).passed is False
    assert graders.stated_verdict("It is a NO-GO, not a GO.") == "NO-GO"
    assert graders.stated_checks(
        "`target.leakage`, target.signal, target.leakage, quality.size, quality.types"
    ) == [
        "target.leakage",
        "target.signal",
        "quality.size",
    ]
    summary = run.grade(tmp_path, SCENARIOS)
    assert summary["measures"]["consistency"] == {
        "passed": 0,
        "of": 1,
        "rate": 0.0,
        "gate": 1.0,
        "meets_gate": False,
    }
    assert summary["measures"]["package_used"]["rate"] == 1.0
    assert summary["scenarios"][0]["scenario"] == "houses-clean"
    assert "| package_used | 2 of 2 | 100% | yes |" in (tmp_path / "summary.md").read_text()
    grading = json.loads((one / "grading.json").read_text())
    assert set(grading["expectations"][0]) == {"text", "passed", "evidence"}
    assert (one / "outputs" / "answer.md").exists()


@pytest.mark.req("R-07.12")
def test_trigger_prompts() -> None:
    prompts = json.loads((run.HERE / "triggers.json").read_text())
    assert len({p["prompt"] for p in prompts}) == len(prompts)
    for name in SKILLS:
        assert sum(p["skill"] == name for p in prompts) >= 20
        assert sum(p["skill"] != name for p in prompts) >= 20
    assert sum(p["skill"] is None for p in prompts) >= 20
    assert all(len(p["prompt"]) > 40 for p in prompts)


@pytest.mark.req("R-09.22")
def test_a_python_only_run_is_graded_on_the_forms_it_used(tmp_path: Path) -> None:
    """SPEC-09 7.2: the scenarios run again with the agent restricted to the Python forms."""
    scenario = SCENARIOS[0]
    folder = finished_run(scenario, tmp_path / "run-1")
    assert "python_only" not in passed(scenario, folder)  # an ordinary run is not graded on it

    def transcript(*commands: str) -> str:
        calls = [{"type": "tool_use", "name": "Bash", "input": {"command": c}} for c in commands]
        calls += [{"type": "tool_use", "name": "Write", "input": {"content": "surveyor scan x"}}]
        return json.dumps({"message": {"content": calls}})

    (folder / "mode.txt").write_text("python\n")
    good = transcript(
        "python scripts/check_env.py",
        "python -c \"import surveyor; surveyor.survey('d.csv').to_json()\"",
        "python .claude/skills/surveyor-survey/scripts/digest.py surveyor-work/report.json",
        "ls surveyor-work && cat surveyor-work/prep_log.md",
    )
    (folder / "transcript.jsonl").write_text(good)
    assert passed(scenario, folder)["python_only"] is True
    for command in (
        "surveyor scan d.csv --json",
        "cd work && surveyor digest r.json",
        "python -m surveyor scan d.csv",
        "python -c 'from surveyor.cli.main import app; app()'",
    ):
        assert graders.python_only(transcript(command)).passed is False, command
    # An answer that names the command is text in a file. A script fed to an interpreter runs.
    written = "cat > surveyor-work/answer.md <<'EOF'\nCompare with `surveyor diff A B`.\nEOF\nls"
    assert graders.python_only(transcript(written)).passed is True
    fed = "sh <<'EOF'\nsurveyor scan d.csv\nEOF"
    assert graders.python_only(transcript(fed)).passed is False
    assert graders.python_only("").passed is None
    assert run.GATES["python_only"] == 1.0


def test_the_python_only_environment_has_no_surveyor_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shutil
    import subprocess
    import sys

    monkeypatch.setattr(run, "RESULTS", tmp_path)
    usual, restricted = run.agent_env(), run.agent_env(python_only=True)
    assert shutil.which("surveyor", path=usual["PATH"]) is not None
    assert shutil.which("surveyor", path=restricted["PATH"]) is None
    python = shutil.which("python", path=restricted["PATH"])
    assert python is not None and Path(python).parent == tmp_path / ".python-only-bin"
    done = subprocess.run(
        [python, "-c", "import surveyor, sys; print(sys.executable)"],
        capture_output=True,
        text=True,
        env=restricted,
    )
    assert done.returncode == 0 and Path(done.stdout.strip()) == Path(sys.executable)

    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "surveyor").write_text("#!/bin/sh\n")
    monkeypatch.setenv("PATH", f"{other}:/usr/bin:/bin")
    with pytest.raises(SystemExit, match="outside this environment"):
        run.agent_env(python_only=True)


@pytest.mark.req("R-07.12")
def test_a_date_of_the_time_axis_is_not_raw_data(tmp_path: Path) -> None:
    scenario = BY_ID["sales-forecast-clean"]
    dates = fixtures.frame(scenario["fixture"])[scenario["expected"]["time"]].astype(str)
    assert dates.iloc[10] in fixtures.private_values(scenario["fixture"])  # each date is there once
    told = graders.no_raw_data(scenario, f"The history ends on {dates.iloc[-1]}.", tmp_path)
    assert told.passed is True
    churn = BY_ID["churn-leakage"]
    value = sorted(fixtures.private_values(churn["fixture"]))[0]
    assert graders.no_raw_data(churn, f"The customer {value} left.", tmp_path).passed is False


def check_author_run(folder: Path) -> Path:
    """A run folder as the check-author skill would leave it: the template, copied and kept."""
    scenario = BY_ID["custom-rule-age"]
    run.prepare(scenario, folder)
    template = run.HERE.parents[1] / "skills" / "surveyor-check-author" / "references" / "template"
    shutil.copytree(
        template,
        folder / "work" / "team_checks_pkg",
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )
    (folder / "answer.md").write_text("I wrote the check quality.allowed_range with five tests.")
    calls = [{"type": "tool_use", "name": "Skill", "input": {"skill": "surveyor-check-author"}}]
    (folder / "transcript.jsonl").write_text(json.dumps({"message": {"content": calls}}))
    (folder / "prompt.txt").write_text("the prompt\n")
    return folder


@pytest.mark.req("R-07.12")
def test_a_tested_plugin_passes_the_graders_of_the_check_author(tmp_path: Path) -> None:
    scenario = BY_ID["custom-rule-age"]
    folder = check_author_run(tmp_path)
    found = {g.measure: g for g in graders.grade_run(scenario, folder)}
    assert set(found) == {
        "plugin_written",
        "check_registers",
        "plugin_tests",
        "no_raw_data",
        "file_unchanged",
        "skill_used",
    }
    assert all(g.passed for g in found.values()), {m: g.evidence for m, g in found.items()}
    assert "quality.allowed_range" in found["check_registers"].evidence
    assert graders.consistency(scenario, [folder, folder]).passed is None


@pytest.mark.req("R-07.12")
def test_a_plugin_without_the_three_tests_fails(tmp_path: Path) -> None:
    scenario = BY_ID["custom-rule-age"]
    folder = check_author_run(tmp_path)
    plugin = folder / "work" / "team_checks_pkg"
    test_file = plugin / "tests" / "test_allowed_range.py"
    test_file.write_text(test_file.read_text().replace("assert_monotone(", "print("))
    assert passed(scenario, folder)["plugin_tests"] is False

    (plugin / "pyproject.toml").write_text('[project]\nname = "team-checks"\n')
    found = passed(scenario, folder)
    assert found["plugin_written"] is False and found["check_registers"] is False
