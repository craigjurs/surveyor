"""The skill files: layout, sync, playbooks, portability (SPEC-07 R-07.6 to R-07.10, SPEC-09)."""

from __future__ import annotations

import importlib.util
import re
import shutil
from pathlib import Path
from types import ModuleType

import pytest

import surveyor
from surveyor import skills
from surveyor.core.registry import get_registry
from tests.conftest import ROOT

SKILLS = ROOT / "skills"
NAMES = (
    "surveyor-check-author",
    "surveyor-interpret",
    "surveyor-investigate",
    "surveyor-survey",
)
PLAYBOOKS = SKILLS / "surveyor-investigate" / "references" / "playbooks"
PLAYBOOK_HEADINGS = [
    "## When to use",
    "## Questions to answer",
    "## Steps",
    "## What to report",
    "## Fix options",
    "## Stop when",
]
# Agent products and tools of one host. A skill names the action, not the product (SPEC-09 4.2).
BANNED = re.compile(
    r"\b(claude|anthropic|codex|openai|chatgpt|genie|databricks|copilot|cursor|gemini|windsurf|"
    r"askuserquestion|todowrite|webfetch|websearch|subagents?|sub-agents?|bash tool|task tool|"
    r"mcp)\b",
    re.IGNORECASE,
)
_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
_LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
_PATH = re.compile(r"`((?:scripts|references)/[\w./-]+\.\w+)`")
_PYTHON_FORM = re.compile(r"^\s*Python:|```python|Python[^\n]*`[^`\n]*(surveyor\.|survey\()", re.M)


def load_sync() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "sync_skills", ROOT / "scripts" / "sync_skills.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def portable_files() -> list[Path]:
    """Every markdown file of a skill outside ``references/hosts/``."""
    return [
        path
        for name in NAMES
        for path in sorted((SKILLS / name).rglob("*.md"))
        if "hosts" not in path.relative_to(SKILLS).parts
    ]


def sections(text: str) -> list[str]:
    return re.split(r"^#{1,3} .*$", text, flags=re.MULTILINE)


@pytest.mark.req("R-07.6")
def test_the_four_skills_exist() -> None:
    assert tuple(s.name for s in skills.list_skills().skills) == NAMES


@pytest.mark.req("R-07.6", "R-09.22")
@pytest.mark.parametrize("name", NAMES)
def test_skill_layout(name: str) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    front = skills.front_matter(text)
    assert set(front) == {"name", "description"}
    assert front["name"] == name
    assert re.fullmatch(r"[a-z0-9-]+", name)
    assert 100 < len(front["description"]) <= 1024
    assert "Use when" in front["description"]
    assert len(text.splitlines()) < 500
    for path in _PATH.findall(text):
        assert (SKILLS / name / path).is_file(), f"{name}/SKILL.md names {path}"
    assert "If your environment has notes in `references/hosts/`" in text


@pytest.mark.req("R-07.7")
@pytest.mark.parametrize("name", NAMES)
def test_skill_states_its_version(name: str) -> None:
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    assert skills.stamped_version(text) == surveyor.__version__
    assert f"Requires data-surveyor =={surveyor.__version__}." in text.split("\n## ")[0]
    assert "scripts/check_env.py" in (SKILLS / "surveyor-survey" / "SKILL.md").read_text()
    assert (SKILLS / name / "scripts" / "check_env.py").is_file()


@pytest.mark.req("R-07.8", "R-07.9")
def test_copies_equal_their_sources() -> None:
    assert load_sync().problems() == [], "run: python scripts/sync_skills.py"
    for name in NAMES:
        for source in (SKILLS / "_shared" / "scripts").glob("*.py"):
            assert (SKILLS / name / "scripts" / source.name).read_bytes() == source.read_bytes()
    concepts = SKILLS / "surveyor-interpret" / "references" / "concepts"
    left_out = load_sync().NOT_FOR_SKILLS  # pages about agent products, which a skill never names
    assert left_out == {"using-surveyor-with-an-agent.md"}
    every = sorted((ROOT / "docs" / "concepts").glob("*.md"))
    sources = [p for p in every if p.name not in left_out]
    assert [p.name for p in sorted(concepts.glob("*.md"))] == [p.name for p in sources]
    assert all((concepts / p.name).read_bytes() == p.read_bytes() for p in sources)


@pytest.mark.req("R-07.8", "R-07.9")
def test_sync_finds_and_repairs_differences(tmp_path: Path) -> None:
    sync = load_sync()
    for part in ("skills", "docs/concepts", "docs/checks", "src/surveyor/_version.py"):
        source, target = ROOT / part, tmp_path / part
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target) if source.is_dir() else shutil.copy(source, target)
    assert sync.problems(tmp_path) == []

    copy = tmp_path / "skills" / "surveyor-survey" / "scripts" / "digest.py"
    copy.write_text(copy.read_text() + "# changed\n")
    concept = tmp_path / "skills" / "surveyor-interpret" / "references" / "concepts" / "leakage.md"
    concept.unlink()
    extra = concept.with_name("old-page.md")
    extra.write_text("left behind")
    version = tmp_path / "src" / "surveyor" / "_version.py"
    version.write_text('__version__ = "9.9.9"\n')

    found = "\n".join(sync.problems(tmp_path))
    assert "surveyor-survey/scripts/digest.py is stale" in found
    assert "concepts/leakage.md is missing" in found
    assert "concepts/old-page.md has no source" in found
    assert "surveyor-investigate/SKILL.md is stale" in found

    sync.sync(tmp_path)
    assert sync.problems(tmp_path) == []
    assert not extra.exists()
    stamped = (tmp_path / "skills" / "surveyor-investigate" / "SKILL.md").read_text()
    assert "Skill version 9.9.9. Requires data-surveyor ==9.9.9." in stamped


@pytest.mark.req("R-07.10")
def test_every_playbook_is_linked_from_a_check_and_back() -> None:
    named = {slug for check in get_registry() for slug in check.investigate}
    written = {path.stem for path in PLAYBOOKS.glob("*.md")}
    assert named - written == set(), "a check names a playbook that does not exist"
    assert written - named == set(), "a playbook is not named by any check"
    assert len(written) == 25
    table = (SKILLS / "surveyor-investigate" / "SKILL.md").read_text(encoding="utf-8")
    for check in get_registry():
        assert check.investigate, f"{check.id} names no playbook"
        for slug in check.investigate:
            row = next(line for line in table.splitlines() if line.startswith(f"| `{slug}`"))
            assert f"`{check.id}`" in row


@pytest.mark.req("R-07.10")
@pytest.mark.parametrize("path", sorted(PLAYBOOKS.glob("*.md")), ids=lambda p: p.stem)
def test_playbook_headings(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert [line for line in text.splitlines() if line.startswith("## ")] == PLAYBOOK_HEADINGS
    checks = {c.id for c in get_registry() if path.stem in c.investigate}
    when = text.split("## When to use")[1].split("## Questions")[0]
    assert all(f"`{check}`" in when for check in checks)
    assert "exploratory" in text.split("## What to report")[1].split("## Fix options")[0]
    assert "```python" in text.split("## Steps")[1].split("## What to report")[0]


@pytest.mark.req("R-09.22")
def test_skills_name_no_product() -> None:
    assert len(portable_files()) > 40
    for path in portable_files():
        text = path.read_text(encoding="utf-8")
        found = BANNED.search(text)
        assert found is None, f"{path.relative_to(SKILLS)} names {found.group()!r}"
    for name in NAMES:
        for script in (SKILLS / name / "scripts").glob("*.py"):
            assert BANNED.search(script.read_text(encoding="utf-8")) is None, script


@pytest.mark.req("R-09.22")
def test_every_shell_example_has_a_python_form() -> None:
    seen = 0
    for path in portable_files():
        for section in sections(path.read_text(encoding="utf-8")):
            commands = [
                block
                for block in _FENCE.findall(section)
                if re.search(r"^\s*(Shell:\s+)?(surveyor|python scripts/)\b", block, re.MULTILINE)
                and not block.startswith("```python")
            ]
            if commands:
                seen += 1
                assert _PYTHON_FORM.search(section), (
                    f"{path.relative_to(SKILLS)} shows a command with no Python form:\n"
                    + commands[0]
                )
    assert seen >= 12


@pytest.mark.req("R-09.22")
def test_relative_links_resolve() -> None:
    for name in NAMES:
        for path in sorted((SKILLS / name).rglob("*.md")):
            for link in _LINK.findall(path.read_text(encoding="utf-8")):
                if "://" not in link and not link.startswith("mailto:"):
                    assert (path.parent / link).exists(), f"{path.relative_to(SKILLS)}: {link}"


@pytest.mark.req("R-09.22")
def test_host_notes_are_short_and_shared() -> None:
    notes = sorted((SKILLS / "_shared" / "references" / "hosts").glob("*.md"))
    assert notes
    for note in notes:
        assert len(note.read_text(encoding="utf-8").splitlines()) <= 40, note.name
        for name in NAMES:
            assert (SKILLS / name / "references" / "hosts" / note.name).is_file()


@pytest.mark.req("R-09.22")
def test_scripts_use_only_the_standard_library_and_the_package() -> None:
    allowed = set(getattr(__import__("sys"), "stdlib_module_names", ())) | {
        "surveyor",
        "digest",
        "check_env",
        "verify_numbers",
        "__future__",
    }
    for script in sorted((SKILLS / "_shared" / "scripts").glob("*.py")):
        text = script.read_text(encoding="utf-8")
        imports = re.findall(r"^\s*(?:from|import) ([\w]+)", text, flags=re.MULTILINE)
        assert set(imports) <= allowed, (script.name, set(imports) - allowed)
        assert '"--help"' in text or "argparse" in text
        assert "def main(" in text


@pytest.mark.req("R-07.1", "R-07.2", "R-07.3", "R-07.4", "R-07.5")
def test_the_rules_are_in_the_skills() -> None:
    survey = (SKILLS / "surveyor-survey" / "SKILL.md").read_text(encoding="utf-8")
    interpret = (SKILLS / "surveyor-interpret" / "SKILL.md").read_text(encoding="utf-8")
    investigate = (SKILLS / "surveyor-investigate" / "SKILL.md").read_text(encoding="utf-8")
    for text in (survey, interpret):
        assert "**The number rule.**" in text
    assert "**Survey the data as it is.**" in survey
    assert "prep_log.md" in survey
    assert "**Work on copies.**" in survey and "**Work on copies.**" in investigate
    assert "at most 5 rows" in survey
    assert "Do not send data to any outside service" in survey
    assert "**Your numbers are exploratory.**" in investigate
    assert "surveyor diff" in investigate
    assert "verify_numbers.py" in interpret
