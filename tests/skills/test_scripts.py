"""The scripts inside the skills (SPEC-07 4.3)."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import surveyor
from surveyor.testing import synth
from tests.conftest import IRIS, ROOT

SCRIPTS = ROOT / "skills" / "surveyor-interpret" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_env  # noqa: E402
import digest as digest_script  # noqa: E402
import verify_numbers  # noqa: E402


def run(script: str, *args: str, **more: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args], capture_output=True, text=True, **more
    )


@pytest.fixture
def report(tmp_path: Path) -> Path:
    frame = synth.with_leakage(synth.make_tabular(n=400, seed=3)[0], "target", "noisy_copy")
    frame = synth.with_missing(frame, 0.4, cols=["x0", "x1"], seed=1)
    frame = synth.with_duplicates(frame, 0.15, seed=1)
    found = surveyor.survey(frame, task="classification", target="target")
    return found.to_json(tmp_path / "report.json")


def problems(report: Path, draft: str) -> list[dict[str, Any]]:
    return verify_numbers.verify(str(report), draft)


@pytest.mark.req("R-07.15")
def test_digest_script_wraps_the_command(report: Path) -> None:
    assert run("digest.py", str(report)).stdout == surveyor.digest(report).to_markdown()
    assert digest_script.digest(str(report)) == surveyor.digest(report).to_markdown()
    as_json = json.loads(run("digest.py", str(report), "--top", "0", "--json").stdout)
    assert as_json == surveyor.digest(report, top=None).model_dump(mode="json")
    assert "report file" in run("digest.py", "--help").stdout


@pytest.mark.req("R-07.15")
def test_digest_script_falls_back_to_the_command(report: Path, tmp_path: Path) -> None:
    """Where ``import surveyor`` fails, the script runs the ``surveyor`` command."""
    fake = tmp_path / "bin" / "surveyor"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\necho "from the command: $@"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"}
    done = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPTS / "digest.py"), "r.json", "--top", "2"],
        capture_output=True,
        text=True,
        env=env,
    )
    assert done.stdout == "from the command: digest r.json --top 2\n"


@pytest.mark.req("R-07.1")
def test_verify_accepts_what_the_digest_shows(report: Path) -> None:
    found = surveyor.digest(report, top=None)
    assert problems(report, found.to_markdown()) == []
    first = found.priorities[0]
    draft = (
        f"**Verdict: {found.verdict}**, grade {found.grade}, overall score {found.overall_score}, "
        f"confidence {found.confidence}.\n\n"
        f"1. `{first.check_id}` scored {first.score}. {first.summary}\n"
        f"   As a percentage that score is {float(first.score) * 100:.0f}%.\n"
        "2. The top 3 issues are listed above, for 400 rows.\n"
    )
    assert problems(report, draft) == []
    written = report.with_name("draft.md")
    written.write_text(found.to_markdown() + draft)
    done = run("verify_numbers.py", str(report), str(written))
    assert (done.returncode, done.stdout) == (0, "Every number matches the report.\n")


@pytest.mark.req("R-07.1")
def test_verify_catches_a_changed_number(report: Path, tmp_path: Path) -> None:
    found = surveyor.digest(report, top=None)
    first = found.priorities[0]
    # A score that no number in the report rounds to. The report also holds run times, which
    # differ from run to run, so the candidates are tried against the verifier itself.
    candidates = (f"{float(first.score) + step / 100:.2f}" for step in range(11, 60))
    wrong = next(c for c in candidates if problems(report, f"`{first.check_id}` scores {c}.\n"))
    wrong_grade = "A" if found.grade != "A" else "F"
    wrong_verdict = "GO" if found.verdict != "GO" else "CAUTION"
    draft = tmp_path / "draft.md"
    draft.write_text(
        f"The overall score is 0.99 and the grade is {wrong_grade}.\n"
        f"`{first.check_id}` has a score of {wrong}.\n"
        f"The verdict is {wrong_verdict}.\n"
        f"Confidence: 0.123\n"
        f"The quality category reaches 0.456.\n"
    )
    found_problems = problems(report, draft.read_text())
    assert [p["line"] for p in found_problems] == [1, 1, 2, 3, 4, 5]
    assert {p["found"] for p in found_problems} == {
        "0.99",
        f"grade {wrong_grade}",
        wrong,
        f"verdict {wrong_verdict}",
        "0.123",
        "0.456",
    }
    by_found = {p["found"]: p["expected"] for p in found_problems}
    assert by_found[wrong] == f"{first.check_id} has score {first.score}"
    assert by_found[f"grade {wrong_grade}"] == f"the grade is {found.grade}"
    assert by_found[f"verdict {wrong_verdict}"] == f"the verdict is {found.verdict}"

    done = run("verify_numbers.py", str(report), str(draft))
    assert done.returncode == 1
    assert f"Line 2: {wrong} is not in the report" in done.stdout
    as_json = json.loads(run("verify_numbers.py", str(report), str(draft), "--json").stdout)
    assert as_json["ok"] is False and len(as_json["mismatches"]) == 6


@pytest.mark.req("R-07.1", "R-07.2")
def test_verify_checks_a_number_against_its_own_check(report: Path) -> None:
    """The score of one check is not accepted on the line of another check."""
    checks = {c.check_id: c.score for c in surveyor.digest(report, top=None).priorities}
    (a, score_a), (_, score_b) = [(k, v) for k, v in checks.items() if v != "0.00"][:2]
    assert score_a != score_b
    assert problems(report, f"`{a}` has a score of {score_a}.") == []
    assert len(problems(report, f"`{a}` has a score of {score_b}.")) == 1


@pytest.mark.req("R-09.22")
def test_verify_flags_a_command_the_reader_cannot_run(report: Path) -> None:
    """In a place without the surveyor command, an answer must name the Python form."""
    draft = "Scan again and compare the two reports with `surveyor diff OLD.json NEW.json`.\n"
    python = 'Compare with `surveyor.diff("OLD.json", "NEW.json").to_text()`. Surveyor diffs.\n'
    assert verify_numbers.verify(str(report), draft, command_here=True) == []
    found = verify_numbers.verify(str(report), draft, command_here=False)
    assert [(p["kind"], p["line"], p["found"]) for p in found] == [("command", 1, "surveyor diff")]
    assert "surveyor.diff(OLD, NEW).to_text()" in found[0]["expected"]
    assert verify_numbers.verify(str(report), python, command_here=False) == []


@pytest.mark.req("R-07.2")
def test_verify_accepts_a_verdict_that_the_line_says_was_not_reached(report: Path) -> None:
    """ "Holding it back from GO" names a verdict the dataset does not have."""
    verdict = surveyor.digest(report).verdict
    other = next(v for v in ("GO", "CAUTION", "NO-GO") if v != verdict)
    fine = f"The verdict is {verdict}, and one check holds it back from {other}.\n"
    also = f"Verdict {verdict}. Not {other}, because of one check.\n"
    wrong = f"The verdict is {other}.\n"
    assert verify_numbers.verify(str(report), fine, command_here=True) == []
    assert verify_numbers.verify(str(report), also, command_here=True) == []
    assert len(verify_numbers.verify(str(report), wrong, command_here=True)) == 1


@pytest.mark.req("R-07.2")
def test_verify_skips_what_is_marked_exploratory(report: Path) -> None:
    draft = (
        "## What I found (exploratory)\n\n"
        "The score of my own model was 0.4242.\n\n"
        "### Details\n\nConfidence 0.777 in this estimate.\n\n"
        "## Surveyor results\n\n"
        "Exploratory: a quick count gave a score of 0.5151.\n"
        "```\nscore 0.6161\n```\n"
    )
    assert problems(report, draft) == []
    assert len(problems(report, draft.replace("(exploratory)", ""))) == 2
    assert problems(report, "My laptop has 16 GB and 12 cores.") == []


@pytest.mark.req("R-07.7")
def test_check_env_here() -> None:
    found = check_env.check_env()
    assert found == {
        "ok": True,
        "version": surveyor.__version__,
        "expected": surveyor.__version__,
        "how": "python",
        "action": "",
        "unmet": [],
    }
    done = run("check_env.py")
    assert done.returncode == 0 and json.loads(done.stdout) == found


@pytest.mark.req("R-07.7")
def test_check_env_names_requirements_that_are_too_old(monkeypatch: pytest.MonkeyPatch) -> None:
    """Found in a workspace: an install without requirements said nothing about what it lacked."""
    from importlib import metadata

    real = metadata.version

    def version(name: str) -> str:
        if name == "pandas":
            return "1.4.4"
        if name == "jinja2":
            raise metadata.PackageNotFoundError(name)
        return real(name)

    monkeypatch.setattr(metadata, "version", version)
    found = check_env.check_env()
    assert found["ok"] is False
    assert isinstance(found["unmet"], list)
    assert sorted(found["unmet"]) == [
        "jinja2 is missing (needs >=3.1)",
        "pandas 1.4.4 (needs >=1.5)",
    ]
    assert "no --no-deps" in str(found["action"])


@pytest.mark.req("R-07.7")
@pytest.mark.parametrize(
    ("reported", "ok", "action"),
    [
        (surveyor.__version__, True, ""),
        ("0.0.1", False, "The package is 0.0.1 and this skill is for"),
        (None, False, "Install the package: pip install data-surveyor=="),
    ],
)
def test_check_env_with_a_fake_command(
    reported: str | None, ok: bool, action: str, tmp_path: Path
) -> None:
    """Python without site packages cannot import surveyor, so the command on PATH decides."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if reported is not None:
        fake = bin_dir / "surveyor"
        fake.write_text(f'#!/bin/sh\necho \'{{"surveyor_version": "{reported}"}}\'\n')
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    done = subprocess.run(
        [sys.executable, "-I", "-S", str(SCRIPTS / "check_env.py")],
        capture_output=True,
        text=True,
        env={"PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin"},
    )
    found = json.loads(done.stdout)
    assert found["ok"] is ok and done.returncode == (0 if ok else 1)
    assert found["version"] == reported
    assert found["how"] == ("shell" if reported else None)
    assert found["action"].startswith(action)


@pytest.mark.req("R-07.7")
def test_check_env_without_a_version_line(tmp_path: Path) -> None:
    skill = tmp_path / "SKILL.md"
    skill.write_text("---\nname: x\n---\nNo stamp here.\n")
    found = check_env.check_env(skill)
    assert found["ok"] is False and "no version line" in str(found["action"])
    assert IRIS.exists()


@pytest.mark.req("R-07.1")
def test_verify_reads_everyday_words_and_measured_values_right(report: Path) -> None:
    """A category is not an everyday word, and a measurement may be quoted beside another check."""
    assert problems(report, "The copies agree on the target, which leaves 1,234 rows.") == []
    assert len(problems(report, "The target category reaches 0.123.")) == 1
    assert len(problems(report, "| target | 0.123 | 1.00 |")) == 1
    found = json.loads(report.read_text())
    leakage = next(r for r in found["results"] if r["check_id"] == "target.leakage")
    auc = next(n for n in verify_numbers._walk(leakage["evidence"]) if "." in n and n != "1.00")
    assert problems(report, f"`target.signal` may be inflated; one column reaches AUC {auc}.") == []
    assert (
        len(problems(report, "`target.signal` may be inflated; one column reaches AUC 0.4321."))
        == 1
    )
