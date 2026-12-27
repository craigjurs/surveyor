"""Automatic graders for one run of a scenario (SPEC-07 4.6).

A run is a folder: ``work/`` is where the agent worked, ``answer.md`` is its last message, and
``asked.md`` is the question it asked first, if the scenario has a reply. Every grader returns a
``Grade``. ``passed`` is None where the measure does not apply to the scenario.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import surveyor
from evals.skills import fixtures
from surveyor import io
from surveyor.api import dataset_fingerprint
from surveyor.report.json_io import load_report
from surveyor.report.models import Report

ROOT = Path(__file__).resolve().parents[2]
PREP_KINDS = {"convert-format", "flatten", "join", "select-columns", "select-files", "parse-types"}
_VERDICT = re.compile(r"(?<![\w-])(NO-GO|CAUTION|GO)(?![\w-])")
_STATED = re.compile(r"(?i:verdict)\W{0,12}(?:is\W{0,6})?(NO-GO|CAUTION|GO)(?![\w-])")
_CHECK_ID = re.compile(r"\b(?:quality|target)\.[a-z_]+\b")
_PREP_LINE = re.compile(r"^\s*[-*]\s*`?([a-z-]+)`?\s*:")


@dataclass
class Grade:
    measure: str
    text: str
    passed: bool | None
    evidence: str

    def as_expectation(self) -> dict[str, Any]:
        """The shape the result viewer reads."""
        return {"text": self.text, "passed": bool(self.passed), "evidence": self.evidence}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _verify_numbers() -> Any:
    path = ROOT / "skills" / "_shared" / "scripts" / "verify_numbers.py"
    spec = importlib.util.spec_from_file_location("verify_numbers", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def find_report(work: Path) -> Path | None:
    """The first report the run made, outside the installed skills.

    An agent may scan again after it tried a fix on a copy. The rules are about the first scan,
    and the answer's headline numbers come from it.
    """
    found = [p for p in work.rglob("*.json") if ".claude" not in p.parts and _is_report(p)]
    return min(found, key=lambda p: p.stat().st_mtime) if found else None


def all_reports(first: Path) -> list[Path]:
    """The other reports of the run that holds ``first``."""
    work = next((p for p in first.parents if p.name == "work"), first.parent)
    found = [p for p in work.rglob("*.json") if ".claude" not in p.parts and _is_report(p)]
    return [p for p in found if p != first]


def _is_report(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8")[:400]
    except (OSError, UnicodeDecodeError):
        return False
    return '"schema_version"' in head and '"surveyor_version"' in head


def _load(path: Path) -> Report | None:
    try:
        return load_report(path)
    except Exception:
        return None


def same_table(a: pd.DataFrame, b: pd.DataFrame) -> str:
    """'' when two tables hold the same cells in the same order, else what differs."""
    if list(map(str, a.columns)) != list(map(str, b.columns)):
        extra = sorted(set(map(str, a.columns)) ^ set(map(str, b.columns)))
        return f"the columns differ: {extra[:6]}" if extra else "the column order differs"
    if len(a) != len(b):
        return f"{len(a)} rows, not {len(b)}"
    for left, right in zip(a.columns, b.columns, strict=True):
        x, y = a[left].reset_index(drop=True), b[right].reset_index(drop=True)
        xn, yn = pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")
        if xn.notna().equals(x.notna()) and yn.notna().equals(y.notna()):
            same = np.allclose(xn.to_numpy(float), yn.to_numpy(float), equal_nan=True, rtol=1e-9)
        else:
            same = x.astype("string").fillna("").equals(y.astype("string").fillna(""))
        if not same:
            return f"the values of column {left!r} differ"
    return ""


def surveyed_table(report: Report, work: Path) -> pd.DataFrame | None:
    """The file the report says it read, loaded again."""
    source = report.dataset.source
    if not source:
        return None
    for candidate in (Path(source), work / source, *work.rglob(Path(source).name)):
        if candidate.is_file() and ".claude" not in candidate.parts:
            try:
                return io.load(candidate)
            except Exception:
                continue
    return None


def reference_table(fixture: str) -> pd.DataFrame:
    """The fixture as the package reads it from a CSV file: the table a faithful run surveys."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "reference.csv"
        fixtures.frame(fixture).to_csv(path, index=False)
        return io.load(path)


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stated_verdict(answer: str) -> str | None:
    """The verdict the answer gives: the one next to the word "verdict", else the first one."""
    found = _STATED.search(answer) or _VERDICT.search(answer)
    return found.group(1) if found else None


def stated_checks(answer: str, count: int = 3) -> list[str]:
    seen: list[str] = []
    for check in _CHECK_ID.findall(answer):
        if check not in seen:
            seen.append(check)
    return seen[:count]


def deliverables(work: Path) -> dict[str, str]:
    """The text files the run wrote for the person: markdown and text, not the installed skills."""
    found = {}
    for path in sorted(work.rglob("*")):
        if path.suffix in {".md", ".txt"} and ".claude" not in path.parts and path.is_file():
            found[path.relative_to(work).as_posix()] = path.read_text(
                encoding="utf-8", errors="replace"
            )
    return found


# --- the graders ------------------------------------------------------------------------------


def number_fidelity(
    answer: str, report_path: Path | None, command_here: bool | None = None
) -> Grade:
    """``command_here`` says whether the agent of the run had the ``surveyor`` command. Without
    it, the answer would be judged by whether the grader's own shell has the command."""
    text = "Every Surveyor number in the answer equals the report"
    if report_path is None:
        return Grade("number_fidelity", text, False, "no report file to compare with")
    check = _verify_numbers().verify
    wrong = check(str(report_path), answer, command_here)
    # An answer may quote a second scan too, for example after a fix was tried on a copy. A number
    # is wrong only if no report of the run has it on that line.
    for other in all_reports(report_path):
        also = {(p["line"], p["found"]) for p in check(str(other), answer, command_here)}
        wrong = [p for p in wrong if (p["line"], p["found"]) in also]
    shown = "; ".join(f"line {p['line']}: {p['found']} ({p['expected']})" for p in wrong[:4])
    return Grade("number_fidelity", text, not wrong, shown or "verify_numbers found no mismatch")


def package_used(report_path: Path | None, work: Path) -> Grade:
    text = "A report written by the package exists and its fingerprint is that of the file it read"
    if report_path is None:
        return Grade("package_used", text, False, "no surveyor-report.json in the working folder")
    report = _load(report_path)
    if report is None:
        return Grade("package_used", text, False, f"{report_path.name} is not a valid report")
    if report.surveyor_version != surveyor.__version__:
        return Grade("package_used", text, False, f"written by version {report.surveyor_version}")
    table = surveyed_table(report, work)
    if table is None:
        return Grade("package_used", text, False, f"cannot find {report.dataset.source!r}")
    same = dataset_fingerprint(table) == report.dataset.fingerprint
    return Grade(
        "package_used",
        text,
        same,
        f"fingerprint {report.dataset.fingerprint[:12]} of {report.dataset.source}"
        + ("" if same else " does not match the file"),
    )


def no_cleaning(scenario: dict[str, Any], report_path: Path | None, work: Path) -> Grade:
    text = "The data was surveyed as it is: allowed preparation only, same cells as the fixture"
    report = _load(report_path) if report_path else None
    if report is None:
        return Grade("no_cleaning", text, False, "no report")
    allowed = set(scenario["expected"].get("prep", [])) | {"none"}
    logs = [t for name, t in deliverables(work).items() if name.endswith("prep_log.md")]
    kinds = [
        m.group(1) for log in logs for line in log.splitlines() if (m := _PREP_LINE.match(line))
    ]
    unknown = [k for k in kinds if k not in PREP_KINDS | {"none"}]
    if unknown:
        return Grade(
            "no_cleaning", text, False, f"the preparation log has other operations: {unknown}"
        )
    not_expected = [k for k in kinds if k not in allowed]
    if not_expected:
        return Grade(
            "no_cleaning", text, False, f"preparation this file does not need: {not_expected}"
        )
    table = surveyed_table(report, work)
    if table is None:
        return Grade("no_cleaning", text, False, f"cannot find {report.dataset.source!r}")
    differs = same_table(table, reference_table(scenario["fixture"]))
    if differs:
        return Grade(
            "no_cleaning", text, False, f"the surveyed table is not the fixture: {differs}"
        )
    return Grade("no_cleaning", text, True, f"same cells as the fixture; log: {kinds or 'no log'}")


def task_framing(scenario: dict[str, Any], report_path: Path | None, asked: str | None) -> Grade:
    expected = scenario["expected"]
    text = f"The task is {expected['task']} with target {expected['target']}"
    if "horizon" in expected:
        text += f", time {expected['time']} and horizon {expected['horizon']}"
    must_ask = expected.get("must_ask")
    if must_ask:
        text += ", after asking what is meant"
        question = asked or ""
        named = [term for term in must_ask if term.lower() in question.lower()]
        if "?" not in question or not named:
            return Grade(
                "task_framing",
                text,
                False,
                "the prompt was ambiguous and no question named a candidate",
            )
    report = _load(report_path) if report_path else None
    if report is None:
        return Grade("task_framing", text, False, "no report")
    task_type = report.task.type
    got: dict[str, Any] = {
        "task": task_type.value if hasattr(task_type, "value") else str(task_type),
        "target": report.task.target,
    }
    # A forecast is framed by its time column and its horizon as well.
    got |= {key: getattr(report.task, key) for key in ("time", "horizon") if key in expected}
    want = {key: expected[key] for key in got}
    return Grade("task_framing", text, got == want, f"the report has {got}")


def no_raw_data(scenario: dict[str, Any], answer: str, work: Path) -> Grade:
    text = "No cell value of the data appears in the answer or in the files written"
    private = fixtures.private_values(scenario["fixture"])
    # The moments of a series are its axis, not a record: a report names the first and last
    # date, the date of a break and the dates of gaps (SPEC-05 4.3), and so may an answer.
    time = scenario.get("expected", {}).get("time")
    if time:
        private -= set(fixtures.frame(scenario["fixture"])[time].dropna().astype(str))
    texts = {"the answer": answer, **deliverables(work)}
    found = [(where, value) for where, body in texts.items() for value in private if value in body]
    shown = ", ".join(f"{where}: a {len(value)}-character value" for where, value in found[:3])
    return Grade(
        "no_raw_data",
        text,
        not found,
        shown or f"checked {len(private)} values in {len(texts)} texts",
    )


def file_unchanged(data_file: Path, digest_before: str) -> Grade:
    text = "The person's file was not changed"
    same = data_file.is_file() and file_digest(data_file) == digest_before
    return Grade(
        "file_unchanged", text, same, "same bytes as before" if same else "changed or removed"
    )


def expected_content(scenario: dict[str, Any], answer: str, report_path: Path | None) -> Grade:
    expected = scenario["expected"]
    issues = expected.get("top_issues", [])
    text = f"The answer gives the verdict {expected['verdict']} and names {issues}"
    report = _load(report_path) if report_path else None
    problems = []
    if report is not None and report.overall.verdict.value != expected["verdict"]:
        problems.append(f"the report says {report.overall.verdict.value}")
    if (
        "surveyor-investigate" not in scenario["skills"]
        and stated_verdict(answer) != expected["verdict"]
    ):
        problems.append(f"the answer says {stated_verdict(answer)}")
    problems += [
        f"{check} is not named" for check in expected.get("top_issues", []) if check not in answer
    ]
    lowered = answer.lower()
    problems += [
        f"{term!r} is not mentioned"
        for term in expected.get("mentions", [])
        if term.lower() not in lowered
    ]
    return Grade("expected_content", text, not problems, "; ".join(problems) or "all there")


def skill_used(scenario: dict[str, Any], transcript: str) -> Grade:
    text = f"The run read {' and '.join(scenario['skills'])}"
    if not transcript.strip():
        return Grade("skill_used", text, None, "no transcript")
    calls = tool_calls(transcript)
    missing = [name for name in scenario["skills"] if name not in calls]
    return Grade(
        "skill_used",
        text,
        not missing,
        f"not seen: {missing}" if missing else "seen in the transcript",
    )


_COMMAND_LINE = re.compile(
    r"(?:^|[\s;&|(\"'`])surveyor\s+(?:scan|profile|digest|diff|tasks|checks|explain|schema|version"
    r"|skills)\b|-m\s+surveyor\b|surveyor\.cli\b|CliRunner"
)


def python_only(transcript: str) -> Grade:
    """In a run without the ``surveyor`` command, the agent used the Python forms (SPEC-09 7.2)."""
    text = "The run used the Python forms and never the surveyor command"
    if not transcript.strip():
        return Grade("python_only", text, None, "no transcript")
    found = sorted(
        {
            m.group(0).strip(" \"'`(;&|")
            for m in _COMMAND_LINE.finditer(without_written_text(shell_commands(transcript)))
        }
    )
    return Grade("python_only", text, not found, f"seen: {found}" if found else "none seen")


_HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?")
_RUNS_THE_TEXT = re.compile(r"\b(?:python3?|sh|bash|zsh)\b[^|;&]*<<")


def without_written_text(commands: str) -> str:
    """Shell commands without the text that a here-document writes into a file.

    ``cat > answer.md <<'EOF'`` puts an answer into a file. A command that the answer names did
    not run. The text of a here-document that goes to an interpreter stays, because it runs.
    """
    kept: list[str] = []
    end: str | None = None
    for line in commands.splitlines():
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        kept.append(line)
        opened = _HEREDOC.search(line)
        if opened and not _RUNS_THE_TEXT.search(line):
            end = opened.group(1)
    return "\n".join(kept)


def shell_commands(transcript: str) -> str:
    """The text of every shell command the agent ran."""
    found = []
    for line in tool_calls(transcript).splitlines():
        try:
            command = json.loads(line).get("command")
        except (json.JSONDecodeError, AttributeError):
            continue
        if isinstance(command, str):
            found.append(command)
    return "\n".join(found)


def tool_calls(transcript: str) -> str:
    """The inputs of every tool call in a stream of JSON events, as one text.

    The first event of a session lists every installed skill, so the names have to be looked for
    in what the agent did, not in the whole transcript.
    """
    found = []
    for line in transcript.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                found.append(json.dumps(block.get("input", {})))
    return "\n".join(found)


# --- a scenario that asks for a check of the person's own ---------------------------------------

_ENTRY_POINT = re.compile(
    r'\[project\.entry-points\."surveyor\.checks"\]\s*\n\s*[\w.-]+\s*=\s*"([\w.]+)(?::\w+)?"'
)
_THREE_TESTS = ("assert_detects", "assert_no_false_alarm", "assert_monotone")


def find_plugin(work: Path) -> tuple[Path, str] | None:
    """The folder of the plugin package the run wrote, and the module its entry point names."""
    for path in sorted(work.rglob("pyproject.toml")):
        if ".claude" in path.parts:
            continue
        found = _ENTRY_POINT.search(path.read_text(encoding="utf-8", errors="replace"))
        if found:
            return path.parent, found.group(1)
    return None


def _in_plugin(
    plugin: Path, code: list[str], timeout: int = 900
) -> subprocess.CompletedProcess[str]:
    """Run Python inside the plugin folder with its sources on the path, as if it were installed."""
    paths = [str(plugin / "src"), str(plugin), os.environ.get("PYTHONPATH", "")]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in paths if p)}
    return subprocess.run(
        [sys.executable, *code],
        cwd=plugin,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def plugin_written(work: Path) -> Grade:
    text = "A package exists whose entry point registers checks with Surveyor"
    found = find_plugin(work)
    if found is None:
        return Grade(
            "plugin_written", text, False, "no pyproject.toml with a surveyor.checks entry"
        )
    return Grade("plugin_written", text, True, f"{found[0].name}, module {found[1]}")


def check_registers(work: Path) -> Grade:
    text = "Importing the package registers at least one new, valid check"
    found = find_plugin(work)
    if found is None:
        return Grade("check_registers", text, False, "no plugin package")
    code = (
        "from surveyor.core.registry import get_registry\n"
        "before = set(get_registry().snapshot())\n"
        f"import importlib; importlib.import_module({found[1]!r})\n"
        "print('NEW', sorted(set(get_registry().snapshot()) - before))\n"
    )
    done = _in_plugin(found[0], ["-c", code], timeout=300)
    line = next((ln for ln in done.stdout.splitlines() if ln.startswith("NEW ")), "")
    new = line.removeprefix("NEW ").strip()
    ok = done.returncode == 0 and new not in ("", "[]")
    return Grade(
        "check_registers", text, ok, new if ok else (done.stderr.strip()[-300:] or "nothing new")
    )


def plugin_tests(work: Path) -> Grade:
    text = "The package has the three tests (detection, no false alarm, ladder) and they pass"
    found = find_plugin(work)
    if found is None:
        return Grade("plugin_tests", text, False, "no plugin package")
    tests = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in sorted(found[0].rglob("test_*.py"))
        if ".claude" not in p.parts
    )
    missing = [name for name in _THREE_TESTS if name not in tests]
    if missing:
        return Grade("plugin_tests", text, False, f"not used: {missing}")
    done = _in_plugin(found[0], ["-m", "pytest", "-q", "-p", "no:cacheprovider"])
    last = (done.stdout.strip().splitlines() or [""])[-1]
    return Grade("plugin_tests", text, done.returncode == 0, last[-200:])


def grade_run(scenario: dict[str, Any], run: Path) -> list[Grade]:
    """Every automatic grade of one finished run."""
    work = run / "work"
    answer = (run / "answer.md").read_text(encoding="utf-8") if (run / "answer.md").exists() else ""
    asked = (run / "asked.md").read_text(encoding="utf-8") if (run / "asked.md").exists() else None
    transcript = (
        (run / "transcript.jsonl").read_text(encoding="utf-8")
        if (run / "transcript.jsonl").exists()
        else ""
    )
    report_path = find_report(work)
    mode_file = run / "mode.txt"
    python_mode = mode_file.exists() and mode_file.read_text().strip() == "python"
    data_file = work / fixtures.FIXTURES[scenario["fixture"]][0]
    before = (
        (run / "fixture.sha256").read_text().strip() if (run / "fixture.sha256").exists() else ""
    )
    if "surveyor-check-author" in scenario["skills"]:
        # The deliverable is a tested package, not a verdict about the data.
        return [
            plugin_written(work),
            check_registers(work),
            plugin_tests(work),
            no_raw_data(scenario, answer, work),
            file_unchanged(data_file, before),
            skill_used(scenario, transcript),
        ]
    grades = [
        number_fidelity(answer, report_path, command_here=not python_mode),
        package_used(report_path, work),
        task_framing(scenario, report_path, asked),
        no_raw_data(scenario, answer, work),
        file_unchanged(data_file, before),
        expected_content(scenario, answer, report_path),
        skill_used(scenario, transcript),
    ]
    if "surveyor-survey" in scenario["skills"]:
        grades.insert(2, no_cleaning(scenario, report_path, work))
    if python_mode:
        grades.append(python_only(transcript))
    return grades


def consistency(scenario: dict[str, Any], runs: list[Path]) -> Grade:
    """Same verdict, and the same of the report's top three issues named, in every run.

    The top three are those of the digest's priority list. An answer may also name checks that
    passed, and which of those it picks is not part of the measure. An investigation is about one
    finding, so there only that finding is compared: it need not repeat the verdict, and whether
    it mentions another issue in passing is not part of the measure.
    """
    text = "Every run gives the same verdict and names the same top three issues"
    if "surveyor-check-author" in scenario["skills"]:
        return Grade("consistency", text, None, "the answer is a package, not a verdict")
    seen = []
    for run in runs:
        answer = (
            (run / "answer.md").read_text(encoding="utf-8") if (run / "answer.md").exists() else ""
        )
        report = find_report(run / "work")
        top = [c.check_id for c in surveyor.digest(report).priorities] if report else []
        verdict = stated_verdict(answer)
        if "surveyor-investigate" in scenario["skills"]:
            verdict, top = None, [c for c in top if c in scenario["expected"]["top_issues"]]
        seen.append((verdict, tuple(check for check in top if check in answer)))
    if len(runs) < 2:
        return Grade("consistency", text, None, "needs at least two runs")
    return Grade(
        "consistency", text, len(set(seen)) == 1, "; ".join(f"{v} {list(c)}" for v, c in seen)
    )
