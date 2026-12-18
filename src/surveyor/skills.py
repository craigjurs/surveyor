"""The agent skills that ship with the package, and how to install them (SPEC-09 4.3).

    surveyor.skills.list_skills()
    surveyor.skills.path()
    surveyor.skills.install(host="claude-code")
    surveyor.skills.instructions()

Each function returns what the matching ``surveyor skills`` command prints with ``--json``.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from pydantic import BaseModel

from surveyor._version import __version__
from surveyor.core.errors import ErrorCode, InputError, SurveyorError

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

SCOPES = ("user", "project", "workspace")
SHARED_SCOPE = "workspace"
STAMP = re.compile(r"^Skill version (\S+)\. Requires data-surveyor ==(\S+)\.$", re.MULTILINE)
_FRONT = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_INSIDE_DATABRICKS = "DATABRICKS_RUNTIME_VERSION"
_IGNORED = ("__pycache__", ".DS_Store")


class SkillInfo(BaseModel):
    name: str
    description: str
    version: str
    files: list[str]


class SkillList(BaseModel):
    skills: list[SkillInfo]


class SkillsPath(BaseModel):
    path: str


class InstalledSkill(BaseModel):
    name: str
    version: str
    action: str
    """``installed``, ``replaced`` or ``unchanged``; with ``dry_run`` what would happen."""
    files: list[str]


class InstallResult(BaseModel):
    host: str | None
    scope: str | None
    target: str
    remote: bool
    dry_run: bool
    skills: list[InstalledSkill]


class Instructions(BaseModel):
    text: str


class HostInfo(BaseModel):
    name: str
    scopes: dict[str, str]
    remote: str | None
    instruction_file: str


def path() -> Path:
    """The folder that holds the packaged skills."""
    packaged = Path(str(files("surveyor"))) / "_skills"
    if packaged.is_dir():
        return packaged
    # A source checkout: the wheel copies skills/ into surveyor/_skills when it is built.
    source = Path(__file__).resolve().parents[2] / "skills"
    if source.is_dir():
        return source
    raise SurveyorError(
        "The skills are missing from this installation.",
        hint="Install data-surveyor again from a wheel.",
    )


def list_skills() -> SkillList:
    return SkillList(skills=[_read_skill(folder) for folder in _skill_folders()])


def hosts() -> list[HostInfo]:
    """The hosts in the registry."""
    text = files("surveyor").joinpath("_hosts.toml").read_text(encoding="utf-8")
    return [
        HostInfo(
            name=name,
            scopes={scope: entry[scope] for scope in SCOPES if scope in entry},
            remote=entry.get("remote"),
            instruction_file=entry.get("instruction_file", ""),
        )
        for name, entry in tomllib.loads(text).items()
    ]


def install(
    host: str | None = None,
    scope: str = "user",
    dest: str | Path | None = None,
    force: bool = False,
    dry_run: bool = False,
    yes: bool = False,
    profile: str | None = None,
) -> InstallResult:
    """Copy every skill to where ``host`` looks for skills, or to the folder ``dest``.

    A skill that is already there is replaced when it is the same version of the same skill.
    Another version, or a folder that Surveyor did not write, needs ``force``. ``dry_run`` reports
    what would happen and writes nothing. ``scope="workspace"`` changes what everyone in a shared
    workspace sees, so it needs ``yes``. ``profile`` names the sign-in profile of a remote host.
    """
    place, target, remote = _resolve(host, scope, dest, profile)
    if remote and scope == SHARED_SCOPE and not (yes or dry_run):
        raise InputError(
            f"Installing to {target} changes the skills of everyone in the workspace.",
            code=ErrorCode.USAGE,
            hint="Run with --dry-run to see what would be written, then with --yes to do it.",
            details={"target": target, "skills": [f.name for f in _skill_folders()]},
        )
    plans = [_plan(place, target, folder, force) for folder in _skill_folders()]
    if not dry_run:
        for folder, plan in zip(_skill_folders(), plans, strict=True):
            if plan.action != "unchanged":
                _write(place, f"{target}/{folder.name}", folder, replace=plan.action == "replaced")
    return InstallResult(
        host=host,
        scope=None if dest is not None else scope,
        target=target,
        remote=remote,
        dry_run=dry_run,
        skills=plans,
    )


def instructions() -> Instructions:
    """One instruction file for a host that cannot load skills (SPEC-09 R-09.28)."""
    from surveyor._instructions import build

    return Instructions(text=build(path()))


# --- where the files go ---------------------------------------------------------------------


class Place(Protocol):
    """A file store: this computer, or a workspace reached over the network."""

    def read(self, path: str) -> bytes | None: ...

    def write(self, path: str, data: bytes) -> None: ...

    def remove(self, path: str) -> None: ...


class LocalPlace:
    def read(self, path: str) -> bytes | None:
        file = Path(path)
        try:
            return file.read_bytes() if file.is_file() else None
        except PermissionError:
            raise _no_permission(path) from None

    def write(self, path: str, data: bytes) -> None:
        file = Path(path)
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        except PermissionError:
            raise _no_permission(path) from None

    def remove(self, path: str) -> None:
        try:
            shutil.rmtree(path, ignore_errors=False)
        except FileNotFoundError:
            pass
        except PermissionError:
            raise _no_permission(path) from None


class DatabricksPlace:
    """Workspace files through ``databricks-sdk``. ``client`` is a ``WorkspaceClient``."""

    def __init__(self, client: Any) -> None:
        self.client = client

    @staticmethod
    def _api(path: str) -> str:
        # The API names workspace paths without the /Workspace mount point.
        return path[len("/Workspace") :] if path.startswith("/Workspace/") else path

    def read(self, path: str) -> bytes | None:
        try:
            with self.client.workspace.download(self._api(path)) as stream:
                return bytes(stream.read())
        except Exception as exc:
            if _is(exc, "NotFound", "ResourceDoesNotExist"):
                return None
            raise _remote_error(exc, path) from None

    def write(self, path: str, data: bytes) -> None:
        api = self._api(path)
        try:
            self.client.workspace.mkdirs(str(PurePosixPath(api).parent))
            # AUTO keeps a script a plain file. The default would turn .py into a notebook,
            # which drops the extension and breaks the links in SKILL.md.
            self.client.workspace.upload(api, data, format=auto_format(), overwrite=True)
            kind = self.client.workspace.get_status(api).object_type
        except Exception as exc:
            raise _remote_error(exc, path) from None
        if kind is not None and getattr(kind, "value", kind) != "FILE":
            raise SurveyorError(
                f"The workspace stored {path} as a {getattr(kind, 'value', kind)}, not as a file.",
                code=ErrorCode.OUTPUT_ERROR,
                hint="Report this to the maintainers. Until it is fixed, copy the folder that "
                "'surveyor skills path' prints into the workspace by hand.",
            )

    def remove(self, path: str) -> None:
        try:
            self.client.workspace.delete(self._api(path), recursive=True)
        except Exception as exc:
            if not _is(exc, "NotFound", "ResourceDoesNotExist"):
                raise _remote_error(exc, path) from None


def auto_format() -> Any:
    """The upload format that decides by file name and content. Tests replace this function."""
    from databricks.sdk.service.workspace import ImportFormat

    return ImportFormat.AUTO


def workspace_client(profile: str | None = None) -> Any:
    """A signed-in ``WorkspaceClient``. Tests replace this function."""
    try:
        from databricks.sdk import WorkspaceClient
    except ImportError:
        raise InputError(
            "Sending skills to Databricks needs the databricks-sdk package.",
            code=ErrorCode.MISSING_EXTRA,
            hint="Install it with: pip install 'data-surveyor[databricks]'",
        ) from None
    try:
        return WorkspaceClient(profile=profile) if profile else WorkspaceClient()
    except Exception as exc:
        raise _remote_error(exc, "the workspace") from None


def _resolve(
    host: str | None, scope: str, dest: str | Path | None, profile: str | None
) -> tuple[Place, str, bool]:
    if dest is not None:
        return LocalPlace(), str(Path(dest).expanduser()), False
    known = {h.name: h for h in hosts()}
    if host is None or host not in known:
        raise InputError(
            f"No host is named {host!r}." if host else "Give a host or a folder.",
            code=ErrorCode.USAGE,
            hint=f"Use --host with one of {', '.join(known)}, or --dest with any folder.",
            details={"hosts": list(known)},
        )
    entry = known[host]
    if scope not in entry.scopes:
        raise InputError(
            f"The host {host} has no {scope!r} scope."
            if entry.scopes
            else f"The host {host} has no known skills folder.",
            code=ErrorCode.USAGE,
            hint=f"Use --scope with one of {', '.join(entry.scopes)}."
            if entry.scopes
            else "Give the folder with --dest.",
            details={"scopes": list(entry.scopes)},
        )
    template = entry.scopes[scope]
    if entry.remote is None:
        return LocalPlace(), str(Path(template).expanduser()), False
    inside = _INSIDE_DATABRICKS in os.environ
    client = workspace_client(profile) if "{user}" in template or not inside else None
    target = template.replace("{user}", _user_name(client)) if client else template
    if inside:  # the workspace is a folder of this computer
        return LocalPlace(), target, False
    return DatabricksPlace(client), target, True


def _user_name(client: Any) -> str:
    try:
        return str(client.current_user.me().user_name)
    except Exception as exc:
        raise _remote_error(exc, "the workspace") from None


# --- one skill ------------------------------------------------------------------------------


def _skill_folders() -> list[Path]:
    return sorted(f for f in path().iterdir() if f.is_dir() and (f / "SKILL.md").is_file())


def skill_files(folder: Path) -> Iterator[Path]:
    for file in sorted(folder.rglob("*")):
        if file.is_file() and not any(part in _IGNORED for part in file.parts):
            yield file


def front_matter(text: str) -> dict[str, str]:
    """The ``key: value`` lines at the top of a ``SKILL.md``. Values can run over several lines."""
    match = _FRONT.match(text)
    found: dict[str, str] = {}
    key = None
    for line in match.group(1).splitlines() if match else []:
        if line[:1] not in (" ", "\t", "") and ":" in line:
            key, _, value = line.partition(":")
            key = key.strip()
            found[key] = value.strip().lstrip(">|").strip()
        elif key and line.strip():
            found[key] = f"{found[key]} {line.strip()}".strip()
    return found


def stamped_version(text: str) -> str | None:
    match = STAMP.search(text)
    return match.group(1) if match else None


def _read_skill(folder: Path) -> SkillInfo:
    text = (folder / "SKILL.md").read_text(encoding="utf-8")
    front = front_matter(text)
    return SkillInfo(
        name=front.get("name", folder.name),
        description=front.get("description", ""),
        version=stamped_version(text) or __version__,
        files=[f.relative_to(folder).as_posix() for f in skill_files(folder)],
    )


def _plan(place: Place, target: str, folder: Path, force: bool) -> InstalledSkill:
    info = _read_skill(folder)
    there = place.read(f"{target}/{folder.name}/SKILL.md")
    action = "installed"
    if there is not None:
        found = stamped_version(there.decode("utf-8", errors="replace"))
        if found != info.version and not force:
            what = f"version {found} of it" if found else "a skill that Surveyor did not install"
            raise InputError(
                f"{target}/{folder.name} already holds {what}.",
                code=ErrorCode.OUTPUT_ERROR,
                hint="Run again with --force to replace it.",
                details={"skill": folder.name, "found": found, "packaged": info.version},
            )
        same = found == info.version and all(
            place.read(f"{target}/{folder.name}/{name}") == (folder / name).read_bytes()
            for name in info.files
        )
        action = "unchanged" if same else "replaced"
    return InstalledSkill(name=folder.name, version=info.version, action=action, files=info.files)


def _write(place: Place, target: str, folder: Path, replace: bool) -> None:
    if replace:
        place.remove(target)
    for file in skill_files(folder):
        place.write(f"{target}/{file.relative_to(folder).as_posix()}", file.read_bytes())


# --- errors ---------------------------------------------------------------------------------


def _is(exc: Exception, *names: str) -> bool:
    return any(cls.__name__ in names for cls in type(exc).__mro__)


def _no_permission(path: str) -> InputError:
    return InputError(
        f"You are not allowed to write to {path}.",
        code=ErrorCode.PERMISSION_DENIED,
        hint="Pick a folder you can write to with --dest, or ask for access.",
    )


def _remote_error(exc: Exception, path: str) -> SurveyorError:
    """Say what went wrong without the exception text, which can hold a token or a host name."""
    if isinstance(exc, SurveyorError):
        return exc
    if _is(exc, "PermissionDenied"):
        return InputError(
            f"You are not allowed to write to {path}.",
            code=ErrorCode.PERMISSION_DENIED,
            hint="Use --scope user, or ask a workspace admin for access.",
        )
    return InputError(
        f"Could not reach Databricks for {path} ({type(exc).__name__}).",
        code=ErrorCode.PERMISSION_DENIED,
        hint="Sign in with 'databricks auth login', or name a profile with --profile.",
    )
