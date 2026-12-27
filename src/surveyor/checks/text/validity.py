"""text.validity: records that are empty or whose text is broken (SPEC-06 4.5.1)."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import TASKS, corpus_of, examples
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.text.records import PLAIN

_MOJIBAKE = re.compile("Ã[\u0080-\u00bf]|â€|Â[\u00a0-\u00bf]|ï»¿")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG = re.compile(r"</?[A-Za-z][^<>\n]{0,200}>")
_BEYOND_LATIN = re.compile(r"[^\x00-\u024f\s\d\W]")
_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
SCRIPTS = ("LATIN", "CYRILLIC", "GREEK", "ARABIC", "HEBREW", "CJK", "DEVANAGARI")
MARKUP_SHARE = 0.05
SCRIPT_SHARE = 0.20
FLAGS = ("empty", "replacement_character", "mojibake", "control_characters", "markup_residue")


@lru_cache(maxsize=65536)
def _script(char: str) -> str | None:
    name = unicodedata.name(char, "")
    if name.startswith(("HIRAGANA", "KATAKANA", "HANGUL")):
        return "CJK"
    return next((s for s in SCRIPTS if name.startswith(s)), None)


def mixed_scripts(text: str) -> bool:
    """More than one script that each covers at least 20% of the letters."""
    others = _BEYOND_LATIN.findall(text)
    if not others:
        return False
    counts = {"LATIN": len(_LATIN.findall(text))}
    for char in others:
        script = _script(char)
        if script is not None:
            counts[script] = counts.get(script, 0) + 1
    letters = sum(counts.values())
    return letters > 0 and sum(n / letters >= SCRIPT_SHARE for n in counts.values()) > 1


@register_check
class Validity(Check):
    id = "text.validity"
    version = "1.0.0"
    investigate = ("text-validity",)
    category = "text"
    title = "Empty and broken text"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Counts records that are empty, that hold characters damaged by a wrong encoding, "
        "control characters, or what is left of HTML tags.",
        why="A model learns whatever it is shown, and a search system finds whatever it is "
        "given. Damaged text teaches a model to write damaged text, and hides a document from "
        "the words that should find it.",
        bad_means="A share of the records has to be repaired or removed before use.",
        analogy="A cookbook where some pages are blank and others were photocopied through a "
        "wet sheet. The recipes on those pages are lost, however good the others are.",
        learn_more=["text-encoding"],
    )
    config_defaults = {"good_share": 0.005, "bad_share": 0.10}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        records = corpus_of(ctx).records
        flags = {name: np.zeros(len(records), dtype=bool) for name in FLAGS}
        mixed = np.zeros(len(records), dtype=bool)
        for i, record in enumerate(records):
            text = record.text
            if not text.strip():
                flags["empty"][i] = True
                continue
            flags["replacement_character"][i] = "\ufffd" in text
            flags["mojibake"][i] = bool(_MOJIBAKE.search(text))
            flags["control_characters"][i] = bool(_CONTROL.search(text))
            # Tags are no surprise in a page that was HTML, nor in code or configuration.
            if not record.html and record.form == PLAIN and "<" in text:
                inside = sum(len(tag) for tag in _TAG.findall(text))
                flags["markup_residue"][i] = inside / len(text) > MARKUP_SHARE
            mixed[i] = mixed_scripts(text)
        bad = np.logical_or.reduce(list(flags.values()))
        bad_share = float(bad.mean())
        counts = {name: int(found.sum()) for name, found in flags.items()}
        worst = max(counts, key=lambda name: counts[name])
        words = {
            "empty": "are empty",
            "replacement_character": "hold the replacement character (a lost character)",
            "mojibake": "hold characters damaged by a wrong encoding",
            "control_characters": "hold control characters",
            "markup_residue": "are more than 5% HTML tags",
        }
        advice = []
        if counts["empty"]:
            advice.append("Remove the empty records, or find out why their text is missing.")
        if counts["replacement_character"] or counts["mojibake"]:
            advice.append(
                "Read the source again with its real encoding (often UTF-8 or Windows-1252). "
                "Characters that were lost can't be repaired afterwards."
            )
        if counts["control_characters"]:
            advice.append("Strip control characters other than tab and line break.")
        if counts["markup_residue"]:
            advice.append("Strip the HTML tags, and keep the text between them.")
        return self.result(
            score=ramp(bad_share, good=p["good_share"], bad=p["bad_share"]),
            summary=f"{count(int(bad.sum()), 'record')} of {len(records):,} ({percent(bad_share)}) "
            f"are empty or broken. Most of them {words[worst]}."
            if bad.any()
            else f"None of the {len(records):,} records is empty or broken.",
            evidence={
                "n_records": len(records),
                "bad_share": bad_share,
                "n_bad": int(bad.sum()),
                "by_problem": counts,
                "mixed_script_records": int(mixed.sum()),
                "example_indexes": examples(bad),
            },
            recommendations=advice,
        )
