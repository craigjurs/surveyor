"""Print the digest of a Surveyor report: verdict, scores and the ordered list of issues.

    python scripts/digest.py REPORT.json [--top 3] [--json]

A thin wrapper around ``surveyor digest``. The package computes the order and writes the numbers,
so the same report always gives the same digest. Quote numbers in the form shown here.

From Python: ``from digest import digest; print(digest("REPORT.json"))``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys

DEFAULT_TOP = 3


def digest_data(report: str, top: int = DEFAULT_TOP) -> dict[str, object]:
    """The digest as a dict. ``top=0`` keeps every check that did not pass."""
    try:
        import surveyor
    except ImportError:
        return dict(json.loads(_command(report, top, "--json")))
    return dict(surveyor.digest(report, top or None).model_dump(mode="json"))


def digest(report: str, top: int = DEFAULT_TOP) -> str:
    """The digest as markdown."""
    try:
        import surveyor
    except ImportError:
        return _command(report, top)
    return str(surveyor.digest(report, top or None).to_markdown())


def _command(report: str, top: int, *more: str) -> str:
    command = shutil.which("surveyor")
    if command is None:
        raise SystemExit("The surveyor package is not installed. Run scripts/check_env.py.")
    done = subprocess.run(
        [command, "digest", report, "--top", str(top), *more], capture_output=True, text=True
    )
    if done.returncode:
        raise SystemExit(done.stderr.strip() or done.stdout.strip())
    return done.stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("report", help="a report file written by surveyor scan")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP, help="issues to show; 0 shows all")
    parser.add_argument("--json", action="store_true", help="print JSON, not markdown")
    args = parser.parse_args(argv)
    if args.json:
        print(json.dumps(digest_data(args.report, args.top), indent=2))
    else:
        print(digest(args.report, args.top), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
