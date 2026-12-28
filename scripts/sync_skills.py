"""Keep the copies inside ``skills/`` equal to their sources (SPEC-07 R-07.8 and R-07.9).

    python scripts/sync_skills.py           # write the copies
    python scripts/sync_skills.py --check   # exit with 1 if a copy is missing, stale or extra

Sources and where they go:

- ``skills/_shared/scripts/``           -> ``skills/<skill>/scripts/``
- ``skills/_shared/references/hosts/``  -> ``skills/<skill>/references/hosts/``
- ``docs/concepts/``                    -> ``skills/surveyor-interpret/references/concepts/``
  (without the page about agent products, which a skill must not name)
- ``docs/checks/``                      -> ``skills/surveyor-interpret/references/checks/``

The check pages go along because the concept docs link to them.

It also stamps the package version into each ``SKILL.md`` and into the plugin manifest, because a
skill ships inside the package and must match it (SPEC-09 4.2).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
SHARED = SKILLS / "_shared"
CONCEPTS_FOR = "surveyor-interpret"
DOCS = ("concepts", "checks")
# Pages for people, about agent products. A skill names no product (SPEC-09 4.2), so they stay out.
NOT_FOR_SKILLS = frozenset({"using-surveyor-with-an-agent.md"})
_VERSION_KEY = re.compile(r'"version": "[^"]*"')
STAMP = re.compile(r"^Skill version \S+\. Requires data-surveyor ==\S+\.$", re.MULTILINE)


def package_version(root: Path = ROOT) -> str:
    text = (root / "src" / "surveyor" / "_version.py").read_text(encoding="utf-8")
    return re.search(r'__version__ = "([^"]+)"', text).group(1)  # type: ignore[union-attr]


def skill_folders(skills: Path = SKILLS) -> list[Path]:
    return sorted(p for p in skills.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def planned(root: Path = ROOT) -> dict[Path, bytes]:
    """Every generated file with the content it must have."""
    skills, shared = root / "skills", root / "skills" / "_shared"
    version = package_version(root)
    stamp = f"Skill version {version}. Requires data-surveyor =={version}."
    wanted: dict[Path, bytes] = {}
    for skill in skill_folders(skills):
        for source in sorted((shared / "scripts").glob("*.py")):
            wanted[skill / "scripts" / source.name] = source.read_bytes()
        for source in sorted((shared / "references" / "hosts").glob("*.md")):
            wanted[skill / "references" / "hosts" / source.name] = source.read_bytes()
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        if not STAMP.search(text):
            raise SystemExit(f"{skill.name}/SKILL.md has no 'Skill version' line")
        wanted[skill / "SKILL.md"] = STAMP.sub(stamp, text, count=1).encode("utf-8")
    manifest = skills / ".claude-plugin" / "plugin.json"
    if manifest.is_file():  # the plugin carries the version of the package it needs
        wanted[manifest] = _VERSION_KEY.sub(
            f'"version": "{version}"', manifest.read_text(encoding="utf-8"), count=1
        ).encode("utf-8")
    for kind in DOCS:
        for source in sorted((root / "docs" / kind).glob("*.md")):
            if source.name in NOT_FOR_SKILLS:
                continue
            wanted[skills / CONCEPTS_FOR / "references" / kind / source.name] = source.read_bytes()
    return wanted


def generated_folders(root: Path = ROOT) -> list[Path]:
    """Folders that hold only generated files, so anything else in them is stale."""
    skills = root / "skills"
    found = [skills / CONCEPTS_FOR / "references" / kind for kind in DOCS]
    for skill in skill_folders(skills):
        found += [skill / "scripts", skill / "references" / "hosts"]
    return found


def problems(root: Path = ROOT) -> list[str]:
    wanted = planned(root)
    found = [
        f"{path.relative_to(root)} is {'missing' if not path.is_file() else 'stale'}"
        for path, content in wanted.items()
        if not path.is_file() or path.read_bytes() != content
    ]
    for folder in generated_folders(root):
        for path in sorted(folder.glob("*")) if folder.is_dir() else []:
            if path.is_file() and path not in wanted:
                found.append(f"{path.relative_to(root)} has no source")
    return found


def sync(root: Path = ROOT) -> list[Path]:
    """Write the copies and remove stale ones. Returns the files that changed."""
    wanted = planned(root)
    changed = []
    for path, content in wanted.items():
        if not path.is_file() or path.read_bytes() != content:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            changed.append(path)
    for folder in generated_folders(root):
        for path in sorted(folder.glob("*")) if folder.is_dir() else []:
            if path.is_file() and path not in wanted:
                path.unlink()
                changed.append(path)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="change nothing; report differences")
    if parser.parse_args(argv).check:
        found = problems()
        for line in found:
            print(line)
        print("run: python scripts/sync_skills.py" if found else "The skills are in sync.")
        return 1 if found else 0
    changed = sync()
    print(f"{len(changed)} files changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
