"""Run the calibration benchmark (SPEC-CAL R-CAL.2).

    python -m benchmarks.run [--offline] [--only NAME] [--phase N] [--update-summary]

Writes every report, ``calibration.md`` and ``summary.json`` to
``benchmarks/results/<date>-<git-sha>/`` and exits with 1 if a test fails.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from benchmarks.harness import load_manifest, markdown, run, summarise

HERE = Path(__file__).parent


def git_sha() -> str:
    """Short commit hash, with ``-dirty`` when tracked files have changed."""
    try:
        done = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--exclude=*"],
            cwd=HERE,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return done.stdout.strip()


def main(argv: Sequence[str] | None = None, results_dir: Path = HERE / "results") -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.run", description=__doc__)
    parser.add_argument("--offline", action="store_true", help="skip network datasets")
    parser.add_argument("--only", metavar="NAME", help="run one manifest entry")
    parser.add_argument("--phase", type=int, metavar="N", help="apply entries up to phase N")
    parser.add_argument(
        "--update-summary",
        action="store_true",
        help="also replace results/latest-summary.json (end of a phase)",
    )
    args = parser.parse_args(argv)

    manifest = load_manifest(HERE / "manifest.toml")
    outcome = run(manifest, offline=args.offline, only=args.only, phase=args.phase)
    sha = git_sha()
    summary = summarise(outcome, sha)
    latest = results_dir / "latest-summary.json"
    previous = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else None

    folder = results_dir / f"{datetime.now(timezone.utc):%Y-%m-%d}-{sha}"
    folder.mkdir(parents=True, exist_ok=True)
    for name, report in outcome.reports.items():
        report.to_json(folder / f"{name}.json")
        report.to_html(folder / f"{name}.html")
    text = markdown(outcome, summary, previous)
    (folder / "calibration.md").write_text(text, encoding="utf-8")
    body = json.dumps(summary, indent=2) + "\n"
    (folder / "summary.json").write_text(body, encoding="utf-8")
    if args.update_summary:
        latest.write_text(body, encoding="utf-8")
    print(text)
    print(f"Results: {folder}")
    return 0 if all(outcome.tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
