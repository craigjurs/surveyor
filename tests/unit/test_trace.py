from __future__ import annotations

from pathlib import Path

import pytest

from scripts.trace import main, read_requirements
from tests.conftest import ROOT

SPEC = """---
spec_id: SPEC-00
status: {status}
---
- **R-00.1** First.
- **R-00.2** (added in 1.1.0) Second, see R-05.20.
- **R-00.3** (withdrawn in 1.1.0) Third.
"""


def repo(root: Path, status: str = "Approved", tested: str = '"R-00.1"') -> Path:
    for folder in ("specs", "tests"):
        (root / folder).mkdir(exist_ok=True)
    (root / "specs" / "00.md").write_text(SPEC.format(status=status))
    (root / "pyproject.toml").write_text('[tool.surveyor-trace]\ncomplete = ["SPEC-00"]\n')
    (root / "tests" / "test_a.py").write_text(
        f"import pytest\n@pytest.mark.req({tested})\ndef test_one(): ...\n"
    )
    return root


@pytest.mark.req("R-00.31")
def test_untested_requirement_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([], repo(tmp_path)) == 1
    out = capsys.readouterr().out
    assert "Untested: R-00.2" in out
    assert "test_a::test_one" in out
    assert "R-00.3" not in out


@pytest.mark.req("R-00.31")
def test_complete_and_draft_specs_pass(tmp_path: Path) -> None:
    assert main([], repo(tmp_path, tested='"R-00.1", "R-00.2"')) == 0
    assert main([], repo(tmp_path, status="Draft")) == 0


@pytest.mark.req("R-00.31")
def test_unknown_ids_in_tests_fail(tmp_path: Path) -> None:
    assert main([], repo(tmp_path, tested='"R-00.1", "R-00.2", "R-00.99"')) == 1


@pytest.mark.req("R-00.31")
def test_this_repository_is_traced(capsys: pytest.CaptureFixture[str]) -> None:
    found = read_requirements(ROOT / "specs")
    assert len([r for r in found if r.startswith("R-00.")]) == 39
    assert len([r for r in found if r.startswith("R-CAL.")]) == 6
    assert main(["--markdown", "--spec", "SPEC-00"]) == 0, capsys.readouterr().out
