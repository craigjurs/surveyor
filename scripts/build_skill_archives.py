"""Write one ``<skill-name>.skill`` archive for each skill (SPEC-07 R-07.13).

    python scripts/build_skill_archives.py            # into dist/skills/
    python scripts/build_skill_archives.py --out DIR

An archive is the skill folder zipped, with the folder itself as the one top-level entry. The
files get a fixed date, so the same skill always gives the same bytes.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_FIXED_DATE = (2020, 1, 1, 0, 0, 0)
_LEFT_OUT = frozenset({"__pycache__", ".pytest_cache", ".DS_Store"})


def skill_folders(skills: Path) -> list[Path]:
    return sorted(p for p in skills.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def build(skill: Path, out: Path) -> Path:
    """The archive of one skill folder."""
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{skill.name}.skill"
    files = sorted(
        path
        for path in skill.rglob("*")
        if path.is_file() and not _LEFT_OUT & set(path.relative_to(skill).parts)
    )
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            name = (Path(skill.name) / path.relative_to(skill)).as_posix()
            info = zipfile.ZipInfo(name, date_time=_FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "skills")
    args = parser.parse_args(argv)
    for skill in skill_folders(ROOT / "skills"):
        print(build(skill, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
