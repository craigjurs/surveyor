"""Installing the skills (SPEC-09 R-09.23, R-09.24, R-09.28, R-09.29)."""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

import surveyor
from surveyor import skills
from surveyor.cli.main import app
from surveyor.core.errors import InputError
from tests.conftest import ROOT, cli_runner

cli = cli_runner()
NAMES = [
    "surveyor-check-author",
    "surveyor-interpret",
    "surveyor-investigate",
    "surveyor-survey",
]
SECRET = "dapi-MARKER-TOKEN-123"


def tree(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in sorted(folder.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


SOURCE = {
    name: content
    for name, content in tree(ROOT / "skills").items()
    if not name.startswith(("_shared/", ".claude-plugin/"))  # neither is a skill
}


@pytest.fixture
def home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    return tmp_path / "home"


# --- a workspace that lives in a dict -------------------------------------------------------


class NotFound(Exception):
    pass


class PermissionDenied(Exception):
    pass


class _Kind:
    def __init__(self, value: str) -> None:
        self.value = value


class _Status:
    def __init__(self, kind: str) -> None:
        self.object_type = _Kind(kind)


class FakeWorkspace:
    def __init__(self, read_only: tuple[str, ...] = (), notebooks: bool = False) -> None:
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.read_only = read_only
        self.notebooks = notebooks

    def _allowed(self, path: str) -> None:
        if path.startswith(self.read_only) and self.read_only:
            raise PermissionDenied(f"no access with token {SECRET}")

    def download(self, path: str) -> io.BytesIO:
        if path not in self.files:
            raise NotFound(path)
        return io.BytesIO(self.files[path])

    def mkdirs(self, path: str) -> None:
        self._allowed(path)

    def upload(self, path: str, content: bytes, format: Any, overwrite: bool) -> None:
        self._allowed(path)
        assert format == "AUTO" and overwrite
        self.calls.append(("upload", path))
        self.files[path] = content

    def get_status(self, path: str) -> _Status:
        return _Status("NOTEBOOK" if self.notebooks and path.endswith(".py") else "FILE")

    def delete(self, path: str, recursive: bool) -> None:
        self._allowed(path)
        self.calls.append(("delete", path))
        for name in [n for n in self.files if n.startswith(path + "/")]:
            del self.files[name]


class FakeClient:
    def __init__(self, **options: Any) -> None:
        self.workspace = FakeWorkspace(**options)
        self.current_user = self

    def me(self) -> Any:
        return type("User", (), {"user_name": "ada@example.com"})()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, home: Path) -> FakeClient:
    fake = FakeClient()
    monkeypatch.setattr(skills, "workspace_client", lambda profile=None: fake)
    monkeypatch.setattr(skills, "auto_format", lambda: "AUTO")
    return fake


# --- the packaged skills --------------------------------------------------------------------


@pytest.mark.req("R-09.23")
def test_list_and_path() -> None:
    found = skills.list_skills().skills
    assert [s.name for s in found] == NAMES
    assert all(s.version == surveyor.__version__ for s in found)
    assert all("SKILL.md" in s.files and "scripts/digest.py" in s.files for s in found)
    assert found[3].description.startswith("Check whether a table, DataFrame or file is ready")
    assert (skills.path() / "surveyor-survey" / "SKILL.md").is_file()
    printed = cli.invoke(app, ["skills", "list"]).stdout
    assert printed.count(surveyor.__version__) == len(NAMES)
    assert cli.invoke(app, ["skills", "path"]).stdout.strip() == str(skills.path())


@pytest.mark.slow
@pytest.mark.req("R-09.23")
def test_the_wheel_holds_the_skills(tmp_path: Path) -> None:
    """Build the wheel and compare its skills with ``skills/``, file by file."""
    build = [
        sys.executable,
        "-m",
        "pip",
        "wheel",
        str(ROOT),
        "--no-deps",
        "-w",
        str(tmp_path),
        "-q",
    ]
    if importlib.util.find_spec("pip") is None and shutil.which("uv"):
        build = ["uv", "build", "--wheel", "--out-dir", str(tmp_path), str(ROOT)]
    done = subprocess.run(build, capture_output=True, text=True)
    if done.returncode:
        pytest.skip(f"could not build a wheel here: {done.stderr[-300:]}")
    (wheel,) = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        prefix = "surveyor/_skills/"
        packaged = {
            name[len(prefix) :]: archive.read(name)
            for name in archive.namelist()
            if name.startswith(prefix) and not name.endswith("/")
        }
        assert "surveyor/_hosts.toml" in archive.namelist()
    assert packaged == SOURCE


# --- installing on this computer ------------------------------------------------------------


@pytest.mark.req("R-09.24")
def test_hosts_are_data() -> None:
    found = {h.name: h for h in skills.hosts()}
    assert set(found) == {"claude-code", "codex", "genie-code", "generic"}
    assert found["codex"].scopes == {"user": "~/.agents/skills", "project": ".agents/skills"}
    assert found["genie-code"].remote == "databricks"
    assert found["generic"].scopes == {}
    assert found["claude-code"].instruction_file == "CLAUDE.md"


@pytest.mark.req("R-09.23", "R-09.24")
@pytest.mark.parametrize(
    ("host", "scope", "where"),
    [
        ("claude-code", "user", "home/.claude/skills"),
        ("claude-code", "project", ".claude/skills"),
        ("codex", "user", "home/.agents/skills"),
        ("codex", "project", ".agents/skills"),
    ],
)
def test_install_for_each_host(host: str, scope: str, where: str, home: Path) -> None:
    found = skills.install(host=host, scope=scope)
    target = home.parent / where
    assert Path(found.target).resolve() == target.resolve()
    assert tree(target) == SOURCE
    assert [(s.name, s.action) for s in found.skills] == [(n, "installed") for n in NAMES]
    assert (found.host, found.scope, found.remote, found.dry_run) == (host, scope, False, False)
    again = skills.install(host=host, scope=scope)
    assert {s.action for s in again.skills} == {"unchanged"}


@pytest.mark.req("R-09.24")
def test_dest_works_for_any_host(home: Path, tmp_path: Path) -> None:
    found = skills.install(dest=tmp_path / "anywhere" / "skills")
    assert tree(tmp_path / "anywhere" / "skills") == SOURCE
    assert (found.host, found.scope) == (None, None)
    printed = cli.invoke(app, ["skills", "install", "--dest", "cli-dest"])
    assert "surveyor-survey" in printed.stdout and "installed" in printed.stdout
    assert tree(tmp_path / "cli-dest") == SOURCE
    assert "is already there" in cli.invoke(app, ["skills", "install", "--dest", "cli-dest"]).stdout


@pytest.mark.req("R-09.24")
def test_install_refuses_another_version(tmp_path: Path) -> None:
    skills.install(dest="d")
    skill = tmp_path / "d" / "surveyor-survey" / "SKILL.md"
    current = skill.read_text()
    skill.write_text(
        current.replace(f"Skill version {surveyor.__version__}.", "Skill version 0.0.1.")
    )
    (tmp_path / "d" / "surveyor-survey" / "old-file.md").write_text("from the old version")

    with pytest.raises(InputError, match=r"already holds version 0\.0\.1") as caught:
        skills.install(dest="d")
    assert caught.value.code.value == "OUTPUT_ERROR"
    assert "--force" in caught.value.hint
    assert skill.read_text() != current  # nothing was written

    found = skills.install(dest="d", force=True)
    assert {s.name: s.action for s in found.skills}["surveyor-survey"] == "replaced"
    assert tree(tmp_path / "d") == SOURCE  # the old file is gone


@pytest.mark.req("R-09.24")
def test_install_refuses_a_skill_it_did_not_write(tmp_path: Path) -> None:
    other = tmp_path / "d" / "surveyor-interpret"
    other.mkdir(parents=True)
    (other / "SKILL.md").write_text("---\nname: surveyor-interpret\n---\nSomeone else's skill.\n")
    with pytest.raises(InputError, match="a skill that Surveyor did not install"):
        skills.install(dest="d")
    assert not (tmp_path / "d" / "surveyor-survey").exists()
    body = json.loads(cli.invoke(app, ["skills", "install", "--dest", "d", "--json"]).stdout)
    assert body["error"]["code"] == "OUTPUT_ERROR"


@pytest.mark.req("R-09.24")
def test_install_repairs_a_changed_copy(tmp_path: Path) -> None:
    skills.install(dest="d")
    script = tmp_path / "d" / "surveyor-survey" / "scripts" / "digest.py"
    script.write_text("# edited by hand\n")
    found = skills.install(dest="d")
    assert {s.name: s.action for s in found.skills} == {
        "surveyor-check-author": "unchanged",
        "surveyor-interpret": "unchanged",
        "surveyor-investigate": "unchanged",
        "surveyor-survey": "replaced",
    }
    assert tree(tmp_path / "d") == SOURCE


@pytest.mark.req("R-09.24")
def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    found = skills.install(dest="d", dry_run=True)
    assert found.dry_run and {s.action for s in found.skills} == {"installed"}
    assert not (tmp_path / "d").exists()
    assert (
        "would be installed"
        in cli.invoke(app, ["skills", "install", "--dest", "d", "--dry-run"]).stdout
    )
    assert not (tmp_path / "d").exists()


@pytest.mark.req("R-09.24")
@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({}, "Give a host or a folder"),
        ({"host": "emacs"}, "No host is named 'emacs'"),
        ({"host": "generic"}, "has no known skills folder"),
        ({"host": "codex", "scope": "workspace"}, "has no 'workspace' scope"),
        ({"host": "genie-code", "scope": "project"}, "has no 'project' scope"),
    ],
)
def test_install_usage_errors(options: dict[str, Any], message: str, home: Path) -> None:
    with pytest.raises(InputError, match=message) as caught:
        skills.install(**options)
    assert caught.value.code.value == "USAGE"
    assert caught.value.hint


# --- installing in a Databricks workspace from a laptop --------------------------------------


@pytest.mark.req("R-09.29")
def test_upload_gives_the_same_files(client: FakeClient) -> None:
    found = skills.install(host="genie-code")
    assert found.target == "/Workspace/Users/ada@example.com/.assistant/skills"
    assert (found.remote, found.scope) == (True, "user")
    prefix = "/Users/ada@example.com/.assistant/skills/"  # the API leaves out /Workspace
    uploaded = client.workspace.files
    assert {name[len(prefix) :]: data for name, data in uploaded.items()} == SOURCE
    assert all(name.startswith(prefix) for name in uploaded)
    assert {s.action for s in skills.install(host="genie-code").skills} == {"unchanged"}


@pytest.mark.req("R-09.29")
def test_inside_databricks_the_files_are_copied(
    client: FakeClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """In a notebook the workspace is a folder, so the same files land there without an upload."""
    monkeypatch.setenv("DATABRICKS_RUNTIME_VERSION", "16.4")
    template = str(tmp_path / "Workspace" / "Users" / "{user}" / ".assistant" / "skills")
    entry = skills.HostInfo(
        name="genie-code", scopes={"user": template}, remote="databricks", instruction_file=""
    )
    monkeypatch.setattr(skills, "hosts", lambda: [entry])
    found = skills.install(host="genie-code")
    assert not found.remote and client.workspace.calls == []
    assert tree(Path(template.replace("{user}", "ada@example.com"))) == SOURCE


@pytest.mark.req("R-09.29")
def test_upload_refuses_and_replaces(client: FakeClient) -> None:
    skills.install(host="genie-code")
    key = "/Users/ada@example.com/.assistant/skills/surveyor-survey/SKILL.md"
    files = client.workspace.files
    files[key] = files[key].replace(b"Skill version", b"Skill version 0.0.1. Was version", 1)
    files[key.replace("SKILL.md", "stale.md")] = b"old"
    with pytest.raises(InputError, match="already holds"):
        skills.install(host="genie-code")
    found = skills.install(host="genie-code", force=True)
    assert {s.name: s.action for s in found.skills}["surveyor-survey"] == "replaced"
    assert ("delete", key.rsplit("/", 1)[0]) in client.workspace.calls
    assert key.replace("SKILL.md", "stale.md") not in files


@pytest.mark.req("R-09.29")
def test_upload_dry_run_sends_nothing(client: FakeClient) -> None:
    found = skills.install(host="genie-code", dry_run=True)
    assert found.dry_run and len(found.skills) == len(NAMES) and found.skills[0].files
    assert client.workspace.files == {} and client.workspace.calls == []


@pytest.mark.req("R-09.24", "R-09.29")
def test_the_shared_workspace_needs_a_yes(client: FakeClient) -> None:
    with pytest.raises(InputError, match="everyone in the workspace") as caught:
        skills.install(host="genie-code", scope="workspace")
    assert caught.value.details["target"] == "/Workspace/.assistant/skills"
    assert caught.value.details["skills"] == NAMES
    assert client.workspace.files == {}

    assert skills.install(host="genie-code", scope="workspace", dry_run=True).dry_run
    args = ["skills", "install", "--host", "genie-code", "--scope", "workspace"]
    refused = cli.invoke(app, args, input="n\n")
    assert refused.exit_code == 2 and "Everyone in that workspace" in refused.stderr
    assert client.workspace.files == {}
    assert cli.invoke(app, [*args, "--json"]).exit_code == 2  # never asks when printing JSON

    typed = cli.invoke(app, args, input="y\n")
    assert typed.exit_code == 0, typed.output
    assert len(client.workspace.files) == len(SOURCE)
    assert all(name.startswith("/.assistant/skills/") for name in client.workspace.files)
    assert cli.invoke(app, [*args, "--yes"]).exit_code == 0


@pytest.mark.req("R-09.29", "R-09.16")
def test_no_permission(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    fake = FakeClient(read_only=("/.assistant",))
    monkeypatch.setattr(skills, "workspace_client", lambda profile=None: fake)
    monkeypatch.setattr(skills, "auto_format", lambda: "AUTO")
    with pytest.raises(InputError, match="not allowed to write") as caught:
        skills.install(host="genie-code", scope="workspace", yes=True)
    assert caught.value.code.value == "PERMISSION_DENIED"
    assert SECRET not in json.dumps(caught.value.to_dict())
    printed = cli.invoke(
        app,
        ["skills", "install", "--host", "genie-code", "--scope", "workspace", "--yes", "--json"],
    )
    assert json.loads(printed.stdout)["error"]["code"] == "PERMISSION_DENIED"
    assert SECRET not in printed.stdout + printed.stderr


@pytest.mark.req("R-09.29", "R-09.16")
def test_missing_sign_in(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    class Client:
        def __init__(self, **options: Any) -> None:
            raise ValueError(f"default auth: cannot configure credentials, token={SECRET}")

    package = type(sys)("databricks")
    sdk = type(sys)("databricks.sdk")
    sdk.WorkspaceClient = Client  # type: ignore[attr-defined]
    package.sdk = sdk  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "databricks", package)
    monkeypatch.setitem(sys.modules, "databricks.sdk", sdk)
    for options in ({}, {"profile": "work"}):
        with pytest.raises(InputError, match="Could not reach Databricks") as caught:
            skills.install(host="genie-code", **options)
        assert caught.value.code.value == "PERMISSION_DENIED"
        assert "databricks auth login" in caught.value.hint
        assert SECRET not in json.dumps(caught.value.to_dict())


@pytest.mark.req("R-09.29")
def test_missing_sdk(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    monkeypatch.setitem(sys.modules, "databricks", None)
    monkeypatch.setitem(sys.modules, "databricks.sdk", None)
    with pytest.raises(InputError, match="needs the databricks-sdk package") as caught:
        skills.install(host="genie-code")
    assert caught.value.code.value == "MISSING_EXTRA"
    assert "data-surveyor[databricks]" in caught.value.hint


@pytest.mark.req("R-09.29")
def test_a_script_must_stay_a_file(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    fake = FakeClient(notebooks=True)
    monkeypatch.setattr(skills, "workspace_client", lambda profile=None: fake)
    monkeypatch.setattr(skills, "auto_format", lambda: "AUTO")
    with pytest.raises(surveyor.core.errors.SurveyorError, match="as a NOTEBOOK, not as a file"):
        skills.install(host="genie-code")


@pytest.mark.req("R-09.29")
def test_the_profile_reaches_the_client(monkeypatch: pytest.MonkeyPatch, home: Path) -> None:
    seen: list[str | None] = []
    fake = FakeClient()

    def make(profile: str | None = None) -> FakeClient:
        seen.append(profile)
        return fake

    monkeypatch.setattr(skills, "workspace_client", make)
    monkeypatch.setattr(skills, "auto_format", lambda: "AUTO")
    cli.invoke(app, ["skills", "install", "--host", "genie-code", "--profile", "work", "--dry-run"])
    assert seen == ["work"]


# --- one instruction file -------------------------------------------------------------------


@pytest.mark.req("R-09.28")
def test_the_committed_instruction_file_is_current() -> None:
    committed = (ROOT / "deploy" / "agent_instructions.md").read_text(encoding="utf-8")
    assert committed == skills.instructions().text, (
        "run: surveyor skills instructions --out deploy/agent_instructions.md"
    )


@pytest.mark.req("R-09.28")
def test_the_instruction_file_holds_the_rules(tmp_path: Path) -> None:
    text = skills.instructions().text
    for part in (
        "**The number rule.**",
        "**Survey the data as it is.**",
        "### 2. Frame the task",
        "| The person says | Task | What you need from them |",
        "### 2. Answer in this shape",
        "`leakage.md`:",
        "`leakage-forensics.md`",
        "surveyor skills path",
        "**Your numbers are exploratory.**",
    ):
        assert part in text, part
    assert "Skill version" not in text and "references/hosts/" not in text
    assert not text.startswith("---")
    assert text.count("\n# ") == 0 and text.startswith("# Working with Surveyor")

    assert cli.invoke(app, ["skills", "instructions"]).stdout == text
    done = cli.invoke(app, ["skills", "instructions", "--out", "docs/AGENTS.md"])
    assert done.stdout.strip() == "Wrote docs/AGENTS.md"
    assert (tmp_path / "docs" / "AGENTS.md").read_text(encoding="utf-8") == text


def _load_script(name: str) -> Any:
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.req("R-07.13")
def test_one_archive_for_each_skill(tmp_path: Path) -> None:
    """The skill folder zipped, with the folder as the one top-level entry, the same every time."""
    import zipfile

    build = _load_script("build_skill_archives")
    folders = build.skill_folders(ROOT / "skills")
    assert [f.name for f in folders] == NAMES
    for folder in folders:
        archive = build.build(folder, tmp_path / "a")
        assert archive.name == f"{folder.name}.skill"
        with zipfile.ZipFile(archive) as held:
            names = held.namelist()
            assert f"{folder.name}/SKILL.md" in names
            assert {n.split("/")[0] for n in names} == {folder.name}
            assert not [n for n in names if "__pycache__" in n]
            assert held.read(f"{folder.name}/SKILL.md") == (folder / "SKILL.md").read_bytes()
        assert archive.read_bytes() == build.build(folder, tmp_path / "b").read_bytes()


@pytest.mark.req("R-07.13")
def test_the_plugin_manifest_bundles_the_skills() -> None:
    plugin = json.loads((ROOT / "skills" / ".claude-plugin" / "plugin.json").read_text())
    assert plugin["name"] == "surveyor" and plugin["version"] == surveyor.__version__
    assert plugin["skills"] == "."  # every folder with a SKILL.md beside the manifest
    assert plugin["license"] == "Apache-2.0"
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
    assert market["owner"]["name"] and [p["name"] for p in market["plugins"]] == ["surveyor"]
    assert (ROOT / market["plugins"][0]["source"] / ".claude-plugin" / "plugin.json").is_file()


@pytest.mark.req("R-07.13")
def test_the_release_attaches_the_archives() -> None:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    job = workflow.split("github-release:")[1]
    assert "needs: pypi" in job  # only after the owner approved the upload
    assert "python scripts/build_skill_archives.py" in job
    assert "gh release create" in job and "dist/skills/*.skill" in job
