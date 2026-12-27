"""Check that the Surveyor package is installed and matches this skill.

    python scripts/check_env.py [--skill SKILL.md]

Prints one JSON document: {"ok": bool, "version": ..., "expected": ..., "how": ..., "action": ...,
"unmet": [...]}. "unmet" lists the packages Surveyor needs that are missing or too old here.
"how" says which form of the commands works here: "python" (import surveyor) or "shell" (the
surveyor command). Exit code 0 when ok, 1 when not.

From Python: ``from check_env import check_env; check_env()`` returns the same dict.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "SKILL.md"
STAMP = re.compile(r"^Skill version (\S+)\. Requires data-surveyor ==(\S+)\.$", re.MULTILINE)


def expected_version(skill: Path = SKILL) -> str | None:
    match = STAMP.search(skill.read_text(encoding="utf-8"))
    return match.group(2) if match else None


def installed_version() -> tuple[str | None, str | None]:
    """The version of the package and how it was found."""
    try:
        import surveyor

        return str(surveyor.__version__), "python"
    except ImportError:
        pass
    command = shutil.which("surveyor")
    if command:
        try:
            done = subprocess.run(
                [command, "version", "--json"], capture_output=True, text=True, timeout=120
            )
            return str(json.loads(done.stdout)["surveyor_version"]), "shell"
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            pass
    return None, None


_NEEDS = re.compile(r"^\s*([A-Za-z0-9_.\-]+)\s*(?:\[[^\]]*\])?\s*>=\s*([0-9][0-9A-Za-z.]*)")


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", version)[:3])


def unmet_requirements() -> list[str]:
    """The packages that Surveyor needs and that are missing or too old in this Python.

    An install that skipped the requirements can still import, and then measure on versions that
    Surveyor was never tested on. Requirements of the optional extras are not looked at.
    """
    try:
        from importlib import metadata

        wanted = metadata.requires("data-surveyor") or []
    except Exception:
        return []
    found = []
    for line in wanted:
        requirement, _, marker = line.partition(";")
        if "extra" in marker or ("python_version" in marker and sys.version_info >= (3, 11)):
            continue
        match = _NEEDS.match(requirement)
        if not match:
            continue
        name, least = match.groups()
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            found.append(f"{name} is missing (needs >={least})")
            continue
        if _numbers(have) < _numbers(least):
            found.append(f"{name} {have} (needs >={least})")
    return found


def check_env(skill: Path = SKILL) -> dict[str, object]:
    expected = expected_version(skill)
    version, how = installed_version()
    if version is None:
        action = f"Install the package: pip install data-surveyor=={expected}"
    elif expected is None:
        action = "This skill has no version line. Install the skills again: surveyor skills install"
    elif version != expected:
        action = (
            f"The package is {version} and this skill is for {expected}. Install the skills that "
            "come with the package (surveyor skills install --force), or install the package "
            f"that matches: pip install data-surveyor=={expected}"
        )
    else:
        action = ""
    unmet = unmet_requirements() if how == "python" else []
    if unmet and not action:
        action = (
            "Surveyor is installed without all it needs: " + "; ".join(unmet) + ". Install it "
            "again with its requirements (no --no-deps). In a notebook, follow the install step "
            "of references/hosts/ for your host, then restart Python."
        )
    return {
        "ok": not action,
        "version": version,
        "expected": expected,
        "how": how,
        "action": action,
        "unmet": unmet,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--skill", type=Path, default=SKILL, help="the SKILL.md to read")
    result = check_env(parser.parse_args(argv).skill)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
