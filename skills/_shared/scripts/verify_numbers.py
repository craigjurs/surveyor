"""Check the numbers in a draft answer against a Surveyor report.

    python scripts/verify_numbers.py REPORT.json DRAFT.md [--json]

Looks at every line of the draft that names a check ID or a category, or that uses the words score,
grade, verdict or confidence. Each number on such a line must be in the report, in the form the
digest shows it (0.78), as a percentage of a score (78%), or as it appears in a check's summary.
The grade and the verdict must match too. Lines and sections marked "exploratory" are skipped,
because those numbers are yours and not Surveyor's.

Where the ``surveyor`` command is not installed, as in a notebook, a line that tells the reader to
run ``surveyor diff`` or another command is a mismatch too: the reader can't run it there. Write
the Python form.

Prints the mismatches with the correct values. Exit code 1 when there is one.

From Python: ``from verify_numbers import verify; verify("REPORT.json", open("DRAFT.md").read())``.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digest import digest_data

try:  # the same two forms the digest uses
    from surveyor.report.digest import format_metric, format_score
except ImportError:  # the package is only reachable as a command

    def format_score(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.2f}"

    def format_metric(value: float) -> str:
        if isinstance(value, (bool, int)) or not math.isfinite(value) or value == 0:
            return str(value).lower() if isinstance(value, bool) else str(value)
        decimals = 2 - math.floor(math.log10(abs(value)))
        return str(int(round(value, decimals))) if decimals <= 0 else f"{value:.{decimals}f}"


WORDS = ("score", "grade", "verdict", "confidence")
VERDICTS = ("NO-GO", "INCOMPLETE", "CAUTION", "GO")
SMALL = 10  # whole numbers up to this are counts such as "the top 3"
EVIDENCE = "*evidence"  # key for what every check measured, without scores
NUMBER = re.compile(r"(?<![\w.,-])-?\d[\d,]*(?:\.\d+)?(?![\w]|\.\d)")
_HEADING = re.compile(r"^(#+)\s")
_GRADE = re.compile(r"\bgrade\b[^A-Za-z0-9]{0,12}(?:of |is |an? )?\**`?([A-F])\b(?![a-z'-])")
_VERDICT = re.compile(r"(?<![A-Za-z-])(" + "|".join(VERDICTS) + r")(?![A-Za-z-])")
_NOT_THIS_VERDICT = re.compile(r"\b(?:not|from|short of|reach|reaching)\s+$", re.IGNORECASE)
"""Words before a verdict that say the dataset does not have it, as in "holding it back from GO"."""


def numbers_in(text: str) -> list[str]:
    return [m.group().replace(",", "") for m in NUMBER.finditer(text)]


def _same(a: str, b: str) -> bool:
    try:
        return float(a) == float(b)
    except ValueError:
        return a == b


def _score_forms(value: Any) -> set[str]:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return set()
    shown = format_score(float(value))
    return {shown, f"{float(shown) * 100:.0f}"}


def _walk(value: Any) -> set[str]:
    """Every number inside a piece of the report, in the forms a reader may quote."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, int):
        return {str(value)}
    if isinstance(value, float):
        if not math.isfinite(value):
            return set()
        forms = {format_metric(value), format_score(value)}
        return forms | {format_metric(value * 100)}
    if isinstance(value, str):
        return set(numbers_in(value))
    if isinstance(value, dict):
        return set().union(*[_walk(v) for v in value.values()], set())
    if isinstance(value, list):
        return set().union(*[_walk(v) for v in value], set())
    return set()


def _names_category(lowered: str, category: str) -> bool:
    """True when a line is about a category score. "target" alone is an everyday word here."""
    name = re.escape(category)
    return bool(
        re.search(rf"\b{name}\b\W{{0,3}}category|category\W{{0,3}}`?{name}\b", lowered)
        or re.search(rf"`{name}`", lowered)
        or re.match(rf"\s*\|\s*{name}\s*\|", lowered)
    )


def allowed_numbers(report: dict[str, Any], digest: dict[str, Any]) -> dict[str, set[str]]:
    """The numbers of each check under its ID, and those of the whole report under ''."""
    overall = report["overall"]
    whole = _score_forms(overall["score"]) | _score_forms(overall["confidence"])
    whole |= {str(report["dataset"]["n_rows"]), str(report["dataset"]["n_columns"])}
    whole |= _walk(digest.get("categories", [])) | _walk(report["dataset"].get("warnings", []))
    for scored in report["category_scores"].values():
        whole |= _score_forms(scored["score"]) | _score_forms(scored["confidence"])
        whole |= _score_forms(scored["weight"]) | {format_metric(float(scored["weight"]))}
    impacts = {c["check_id"]: c["impact"] for c in digest.get("priorities", [])}
    found = {"": whole, EVIDENCE: set()}
    for result in report["results"]:
        measured = _walk(result["evidence"]) | _walk(result["summary"])
        measured |= _walk(result["recommendations"])
        found[EVIDENCE] |= measured
        own = _score_forms(result["score"]) | _score_forms(result["confidence"]) | measured
        if result["check_id"] in impacts:
            own.add(impacts[result["check_id"]])
        found[result["check_id"]] = own
    return found


def _lines_to_check(draft: str) -> list[tuple[int, str]]:
    """The lines of the draft outside code blocks and outside anything marked exploratory."""
    kept, fenced, skip_level = [], False, 0
    for number, line in enumerate(draft.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        heading = _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if skip_level and level <= skip_level:
                skip_level = 0
            if "exploratory" in line.lower():
                skip_level = level
        if fenced or skip_level or "exploratory" in line.lower():
            continue
        kept.append((number, line))
    return kept


_SHELL_FORM = re.compile(
    r"(?:^|[\s`(\"'])surveyor\s+(scan|profile|digest|diff|tasks|checks|explain|schema|version"
    r"|skills)\b"
)
_PYTHON_FORM = {
    "scan": "surveyor.survey(...)",
    "profile": "surveyor.profile_data(...)",
    "digest": "surveyor.digest(...)",
    "diff": "surveyor.diff(OLD, NEW).to_text()",
    "tasks": "surveyor.tasks()",
    "checks": "surveyor.list_checks()",
    "explain": "surveyor.explain(...)",
    "schema": "surveyor.report_schema()",
    "version": "surveyor.version_info()",
    "skills": "surveyor.skills",
}


def commands_that_cannot_run(draft: str, command_here: bool | None = None) -> list[dict[str, Any]]:
    """Lines that name a ``surveyor`` shell command where that command does not exist."""
    if command_here is None:
        command_here = shutil.which("surveyor") is not None
    if command_here:
        return []
    problems = []
    for number, line in enumerate(draft.splitlines(), start=1):
        for match in _SHELL_FORM.finditer(line):
            problems.append(
                {
                    "kind": "command",
                    "line": number,
                    "found": f"surveyor {match.group(1)}",
                    "expected": "the surveyor command is not installed here, so write the Python "
                    f"form: {_PYTHON_FORM[match.group(1)]}",
                    "text": line.strip(),
                }
            )
    return problems


def verify(report_path: str, draft: str, command_here: bool | None = None) -> list[dict[str, Any]]:
    """The mismatches between the draft and the report. An empty list means the draft is fine.

    ``command_here`` says whether the ``surveyor`` command exists; by default it is looked up.
    """
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    digest = digest_data(report_path, 0)
    allowed = allowed_numbers(report, digest)
    everything = set().union(*allowed.values())
    scores = {r["check_id"]: format_score(r["score"]) for r in report["results"]}
    categories = [name for name in report["category_scores"]]
    grade, verdict = report["overall"]["grade"], report["overall"]["verdict"]
    problems: list[dict[str, Any]] = []

    for number, line in _lines_to_check(draft):
        lowered = line.lower()
        named = [check for check in scores if check in line]
        about_category = any(_names_category(lowered, c) for c in categories)
        if not (named or about_category or any(word in lowered for word in WORDS)):
            continue
        text = line
        for check in named:  # an ID such as text.pii2 must not give a number
            text = text.replace(check, " ")
        if named:
            # A score belongs to its own check. What a check measured, such as the AUC of one
            # column, may be quoted beside another check.
            pool = set().union(allowed[""], allowed[EVIDENCE], *[allowed[c] for c in named])
        elif "overall" in lowered:  # the headline numbers, not any number of some check
            pool = allowed[""]
        else:
            pool = everything
        for found in numbers_in(text):
            whole = "." not in found
            if whole and abs(int(found)) <= SMALL:
                continue
            if not any(_same(found, ok) for ok in pool):
                expected = (
                    f"{named[0]} has score {scores[named[0]]}"
                    if named
                    else f"the overall score is {format_score(report['overall']['score'])}"
                )
                problems.append(
                    {"line": number, "found": found, "expected": expected, "text": line.strip()}
                )
        for match in _GRADE.finditer(line):
            if match.group(1) != grade:
                problems.append(
                    {
                        "line": number,
                        "found": f"grade {match.group(1)}",
                        "expected": f"the grade is {grade or 'n/a'}",
                        "text": line.strip(),
                    }
                )
        if "verdict" in lowered:
            for match in _VERDICT.finditer(line):
                if _NOT_THIS_VERDICT.search(line[: match.start()]):
                    continue
                if match.group(1) != verdict:
                    problems.append(
                        {
                            "line": number,
                            "found": f"verdict {match.group(1)}",
                            "expected": f"the verdict is {verdict}",
                            "text": line.strip(),
                        }
                    )
    return problems + commands_that_cannot_run(draft, command_here)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("report", help="the report file the draft describes")
    parser.add_argument("draft", help="the draft answer, as a text or markdown file")
    parser.add_argument("--json", action="store_true", help="print JSON, not text")
    args = parser.parse_args(argv)
    problems = verify(args.report, Path(args.draft).read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps({"ok": not problems, "mismatches": problems}, indent=2))
    elif not problems:
        print("Every number matches the report.")
    else:
        for p in problems:
            what = (
                "cannot be run by the reader"
                if p.get("kind") == "command"
                else "is not in the report"
            )
            print(f"Line {p['line']}: {p['found']} {what} ({p['expected']}).")
            print(f"  {p['text']}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
