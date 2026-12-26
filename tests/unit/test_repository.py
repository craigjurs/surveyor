"""Requirements about the repository itself: packaging, tooling and CI."""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Any

import pytest
import yaml

from tests.conftest import ROOT

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

PYPROJECT: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = PYPROJECT["project"]
CI = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))


def steps(job: str) -> str:
    return "\n".join(step.get("run", "") for step in CI["jobs"][job]["steps"])


@pytest.mark.req("R-00.1")
def test_src_layout() -> None:
    import surveyor

    assert (ROOT / "src" / "surveyor" / "__init__.py").samefile(str(surveyor.__file__))


@pytest.mark.req("R-00.2")
def test_distribution_name_and_command() -> None:
    assert PROJECT["name"] == "data-surveyor"
    assert PROJECT["scripts"] == {"surveyor": "surveyor.cli.main:main"}


@pytest.mark.req("R-00.3")
def test_python_versions_and_backend() -> None:
    assert PROJECT["requires-python"] == ">=3.10"
    assert PYPROJECT["build-system"]["build-backend"] == "hatchling.build"


@pytest.mark.req("R-00.4")
def test_core_dependencies() -> None:
    assert {d.replace("'", '"') for d in PROJECT["dependencies"]} == {
        "numpy>=1.23",
        "pandas>=1.5",
        "scipy>=1.11",
        "scikit-learn>=1.3",
        "statsmodels>=0.14",
        "pydantic>=2.5",
        "typer>=0.20",
        "jinja2>=3.1",
        'tomli>=2.0; python_version<"3.11"',
    }
    extras = {"io", "viz", "ts", "genai", "pii", "databricks", "mcp", "app", "all", "dev"}
    assert set(PROJECT["optional-dependencies"]) == extras


@pytest.mark.req("R-00.4")
def test_import_needs_no_extra() -> None:
    code = (
        "import sys\n"
        "for m in ('matplotlib', 'pyarrow', 'openpyxl', 'statsmodels', 'streamlit'):\n"
        "    sys.modules[m] = None\n"
        "import pandas as pd, surveyor, surveyor.testing.synth, surveyor.cli.main\n"
        "surveyor.survey(pd.DataFrame({'a': [1]})).to_html('r.html')\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


@pytest.mark.slow
@pytest.mark.req("R-00.5")
def test_types() -> None:
    assert (ROOT / "src" / "surveyor" / "py.typed").exists()
    assert PYPROJECT["tool"]["mypy"]["strict"] is True
    done = subprocess.run(
        [sys.executable, "-m", "mypy", "src"], cwd=ROOT, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stdout


@pytest.mark.req("R-00.6")
def test_lint() -> None:
    lint = PYPROJECT["tool"]["ruff"]["lint"]
    assert lint["select"] == ["E", "F", "W", "I", "B", "UP", "SIM", "RUF", "NPY", "PD"]
    for command in (["check", "."], ["format", "--check", "."]):
        done = subprocess.run(
            [sys.executable, "-m", "ruff", *command], cwd=ROOT, capture_output=True, text=True
        )
        assert done.returncode == 0, done.stdout


@pytest.mark.req("R-00.7")
def test_ci_covers_the_matrix() -> None:
    matrix = CI["jobs"]["test"]["strategy"]["matrix"]
    assert matrix == {"os": ["ubuntu-latest", "macos-latest"], "python": ["3.10", "3.11", "3.12"]}
    for command in ("ruff check .", "ruff format --check .", "mypy src", "scripts/trace.py"):
        assert command in steps("lint")
    assert "not network" in CI["jobs"]["test"]["env"]["MARKERS"]


@pytest.mark.req("R-CAL.4")
def test_ci_runs_the_offline_benchmark() -> None:
    assert "python -m benchmarks.run --offline" in steps("calibration")
    assert CI["jobs"]["calibration"]["timeout-minutes"] == 15


def test_no_global_randomness() -> None:
    """Build rule 3: no np.random.seed, no random module, no hash() for anything that lasts."""
    banned = re.compile(r"np\.random\.seed|^\s*import random|^\s*from random|(?<![\w.])hash\(")
    for path in (ROOT / "src").rglob("*.py"):
        code = re.sub(r"``.*?``", "", path.read_text(encoding="utf-8"))
        assert not banned.search(code), path


def test_concept_docs_exist_and_have_the_headings() -> None:
    from surveyor.core.registry import get_registry

    concepts = ROOT / "docs" / "concepts"
    slugs = {slug for cls in get_registry() for slug in cls.explanation.learn_more}
    assert slugs <= {p.stem for p in concepts.glob("*.md")}
    assert (concepts / "glossary.md").exists()
    for path in concepts.glob("*.md"):
        if path.name == "glossary.md":  # a list of terms, not a concept page
            continue
        headings = re.findall(r"^## (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
        assert headings == [
            "In one sentence",
            "Analogy",
            "How Surveyor uses it",
            "How to read the number",
            "Pitfalls",
            "Further reading",
        ], path.name


def test_the_glossary_links_to_pages_that_exist() -> None:
    concepts = ROOT / "docs" / "concepts"
    text = (concepts / "glossary.md").read_text(encoding="utf-8")
    links = re.findall(r"\]\((\S+?)\)(?=[\s.,]|$)", text, re.MULTILINE)
    local = [link for link in links if not link.startswith("https://")]
    assert len(local) > 30 and len(links) - len(local) > 20
    assert [link for link in local if not (concepts / link).exists()] == []
    terms = re.findall(r"^\*\*(.+?)\.\*\*", text, re.MULTILINE)
    assert len(terms) == len(set(terms)) > 60
    for term in ("Mutual information", "ROC AUC", "Cross-validation, fold, out-of-fold"):
        assert term in terms


@pytest.mark.req("R-02.9")
def test_release_workflow_is_safe() -> None:
    """Only a version tag starts it, PyPI comes last, and no password is stored."""
    text = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    flow = yaml.safe_load(text)
    assert flow[True] == {"push": {"tags": ["v*"]}}  # YAML 1.1 reads the key "on" as true
    jobs = flow["jobs"]
    assert [jobs[j].get("needs") for j in ("build", "testpypi", "try-it", "pypi")] == [
        None,
        "build",
        "testpypi",
        "try-it",
    ]
    for name in ("testpypi", "pypi"):
        assert jobs[name]["environment"] == name
        assert jobs[name]["permissions"] == {"id-token": "write"}
        assert "pypa/gh-action-pypi-publish" in jobs[name]["steps"][-1]["uses"]
    assert "test.pypi.org" in jobs["testpypi"]["steps"][-1]["with"]["repository-url"]
    assert "secrets." not in text
    assert "password" not in "".join(str(job) for job in jobs.values())


@pytest.mark.req("R-09.1")
def test_the_documentation_check_is_recorded() -> None:
    record = (ROOT / "docs/adr/0019-unity-catalog-and-report-tables.md").read_text(encoding="utf-8")
    for subject in ("databricks-sql-connector", "xxhash64", "DESCRIBE HISTORY", "Genie Code"):
        assert subject in record
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'databricks = ["databricks-sql-connector[pyarrow]>=4.0,<5", "databricks-sdk>=' in project


@pytest.mark.req("R-09.20")
def test_the_databricks_guide_covers_what_the_spec_lists() -> None:
    guide = (ROOT / "docs/databricks.md").read_text(encoding="utf-8")
    for part in (
        "%pip install data-surveyor",
        'surveyor.skills.install(host="genie-code")',
        'surveyor.survey(\n    "uc://main.sales.orders"',
        'report.write_to("uc://main.surveyor")',
        "Genie Agent",
    ):
        assert part in guide, part


@pytest.mark.req("R-09.27")
def test_each_host_has_a_checklist_with_the_same_six_steps() -> None:
    hosts = tomllib.loads((ROOT / "src/surveyor/_hosts.toml").read_text(encoding="utf-8"))
    for host in sorted(set(hosts) - {"generic"}):
        page = (ROOT / "docs" / "hosts" / f"{host}.md").read_text(encoding="utf-8")
        steps = re.findall(r"^- \[[ x]\] \*\*(\d+)\. (.+?)\*\*", page, re.MULTILINE)
        assert [number for number, _ in steps][:6] == list("123456"), host
        assert "**Status:" in page and "## Result" in page, host
        assert "surveyor digest" in page or "surveyor.digest" in page, host
    genie = (ROOT / "docs/hosts/genie-code.md").read_text(encoding="utf-8")
    for extra in ("PERMISSION_DENIED", "fingerprint == b.dataset.fingerprint", "write_to"):
        assert extra in genie


@pytest.mark.req("R-09.21")
def test_the_skill_and_io_functions_need_no_second_import() -> None:
    """Found in the first run in a workspace: ``surveyor.skills`` was missing after the import."""
    code = (
        "import surveyor; surveyor.skills.install; surveyor.skills.list_skills; surveyor.io.resolve"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
