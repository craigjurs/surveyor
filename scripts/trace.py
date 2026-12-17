"""Requirement traceability (specs/README.md).

Lists every requirement defined in ``specs/*.md`` with the tests that cover it. Exits with 1 when
an Approved or Implemented spec that ``[tool.surveyor-trace] complete`` in pyproject.toml names has
a requirement with no test, or when a test names a requirement that does not exist.

    python scripts/trace.py [--spec SPEC-00] [--markdown]
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent

_DEFINITION = re.compile(r"^\s*[-*] \*\*(R-(?:\d\d|CAL)\.\d+)\b([^*]*)\*\*(.*)$")
_FRONT = re.compile(r"^(spec_id|status):\s*(.+?)\s*$", re.MULTILINE)
CHECKED_STATUSES = ("Approved", "Implemented")


@dataclass(frozen=True)
class Requirement:
    id: str
    spec: str
    status: str
    text: str


def read_requirements(specs: Path) -> dict[str, Requirement]:
    """Requirements from definition lines such as ``- **R-00.1** The repository ...``.

    Lines that say "withdrawn" are left out.
    """
    found: dict[str, Requirement] = {}
    for path in sorted(specs.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        front = dict(_FRONT.findall(text.split("\n---", 1)[0])) if text.startswith("---") else {}
        if "spec_id" not in front:
            continue
        status = front.get("status", "").split(" ", 1)[0]
        for line in text.splitlines():
            match = _DEFINITION.match(line)
            if not match or "withdrawn" in line:
                continue
            if match.group(1) in found:
                raise ValueError(f"{match.group(1)} is defined twice")
            found[match.group(1)] = Requirement(
                match.group(1), front["spec_id"], status, match.group(3).strip()
            )
    return found


def read_tests(tests: Path) -> dict[str, list[str]]:
    """Requirement ID -> names of tests with ``@pytest.mark.req("<id>", ...)``."""
    covered: dict[str, list[str]] = {}
    for path in sorted(tests.rglob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            for decorator in node.decorator_list:
                if not (isinstance(decorator, ast.Call) and _is_req(decorator.func)):
                    continue
                for arg in decorator.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        covered.setdefault(arg.value, []).append(f"{path.stem}::{node.name}")
    return covered


def _is_req(func: ast.expr) -> bool:
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "req"
        and isinstance(func.value, ast.Attribute)
        and func.value.attr == "mark"
    )


def _order(requirement_id: str) -> tuple[str, int]:
    spec, number = requirement_id.rsplit(".", 1)
    return spec, int(number)


def main(argv: Sequence[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Trace requirements to tests.")
    parser.add_argument("--spec", help="show one spec only, for example SPEC-00")
    parser.add_argument("--markdown", action="store_true", help="print a table for the packet")
    args = parser.parse_args(argv)

    settings = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    complete = settings["tool"]["surveyor-trace"]["complete"]
    requirements = read_requirements(root / "specs")
    covered = read_tests(root / "tests")

    shown = [r for r in requirements.values() if args.spec in (None, r.spec)]
    shown.sort(key=lambda r: _order(r.id))
    if args.markdown:
        print("| ID | Test(s) |\n|---|---|")
    for r in shown:
        names = covered.get(r.id, [])
        if args.markdown:
            print(f"| {r.id} | {', '.join(f'`{n}`' for n in names) or 'none'} |")
        elif r.spec in complete or names:
            print(f"{r.id:<9} {len(names):>2} test(s)  {', '.join(names) or 'UNTESTED'}")

    untested = [
        r.id
        for r in requirements.values()
        if r.spec in complete and r.status in CHECKED_STATUSES and r.id not in covered
    ]
    unknown = sorted(set(covered) - set(requirements))
    n_due = sum(r.spec in complete for r in requirements.values())
    print(
        f"\n{len(requirements)} requirements in specs/, {n_due} in complete specs "
        f"({', '.join(complete) or 'none'}), {len(untested)} of those untested."
    )
    if untested:
        print(f"Untested: {', '.join(sorted(untested, key=_order))}")
    if unknown:
        print(f"Tests name requirements that do not exist: {', '.join(unknown)}")
    return 1 if untested or unknown else 0


if __name__ == "__main__":
    raise SystemExit(main())
