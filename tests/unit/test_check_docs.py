"""The generated pages in docs/checks (BUILD_AGENT_PROMPT step 6)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.gen_check_docs import main


def test_committed_pages_are_current(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--check"]) == 0, capsys.readouterr().out


def test_stale_pages_are_found_and_fixed(tmp_path: Path) -> None:
    (tmp_path / "quality.gone.md").write_text("old")
    assert main(["--check"], tmp_path) == 1
    assert main([], tmp_path) == 0
    assert not (tmp_path / "quality.gone.md").exists()
    assert main(["--check"], tmp_path) == 0
