"""text.pii: personal data and secrets in the text (SPEC-06 4.5.4)."""

from __future__ import annotations

from importlib.util import find_spec
from typing import Any

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import TASKS, corpus_of
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.severity import Severity
from surveyor.core.task import TaskType
from surveyor.text import pii

MASKED_EXAMPLES = 3
LISTED_RECORDS = 50
NAMED_TYPES = ["PERSON", "LOCATION", "DATE_TIME"]
SPACY_MODELS = ("en_core_web_lg", "en_core_web_md", "en_core_web_sm")
NAMED_RECORDS = 2_000
NAMED_CHARS = 20_000
_WORDS = {
    "email": "email addresses",
    "phone": "phone numbers",
    "credit_card": "card numbers",
    "us_ssn": "US social security numbers",
    "iban": "bank account numbers (IBAN)",
    "ip_address": "IP addresses",
    "secret_key": "secret keys",
    "high_entropy_token": "long random tokens",
    "url_credentials": "addresses with a password in them",
}


_ONE = {
    "email": "email address",
    "phone": "phone number",
    "credit_card": "card number",
    "us_ssn": "US social security number",
    "iban": "bank account number (IBAN)",
    "ip_address": "IP address",
    "secret_key": "secret key",
    "high_entropy_token": "long random token",
    "url_credentials": "address with a password in it",
}


def _counted(n: int, kind: str) -> str:
    return f"1 {_ONE[kind]}" if n == 1 else f"{n:,} {_WORDS[kind]}"


def names_places_dates(texts: list[str]) -> dict[str, Any]:
    """Counts of names of people, places and dates, found by Presidio when it is installed
    with a language model (extra ``pii``). They are counts only and are not part of the score:
    a model that reads names is right less often than a pattern that tests a card number.

    Presidio downloads a language model when none is there. A check makes no network call
    (R-06.1), so without a model on the machine this returns a note and no counts.
    """
    if find_spec("presidio_analyzer") is None or find_spec("spacy") is None:
        return {"looked_for": False, "why": "needs the extra pii: this check finds patterns"}
    from spacy.util import is_package

    model = next((name for name in SPACY_MODELS if is_package(name)), None)
    if model is None:
        return {"looked_for": False, "why": "no spaCy language model is installed"}
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider

    provider = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": model}],
        }
    )
    engine = AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])
    counts = dict.fromkeys(NAMED_TYPES, 0)
    for text in texts:
        for found in engine.analyze(text=text[:NAMED_CHARS], entities=NAMED_TYPES, language="en"):
            counts[found.entity_type] += 1
    return {"looked_for": True, "model": model, "n_records_read": len(texts), "counts": counts}


@register_check
class Pii(Check):
    id = "text.pii"
    version = "1.0.0"
    investigate = ("text-pii",)
    category = "text"
    title = "Personal data and secrets"
    applies_to = TASKS
    requires = frozenset({"text"})
    blocking = True
    explanation = Explanation(
        what="Looks for email addresses, phone numbers, card and account numbers, IP addresses, "
        "secret keys and passwords inside addresses. Each match is tested, so that a number "
        "that only looks like a card is not counted.",
        why="A language model can repeat what it was trained on, word for word, to anybody who "
        "asks the right question. A search system hands the document over as it is. Either "
        "way, what is in the corpus can come out of the product.",
        bad_means="The corpus holds personal data or working secrets. A secret key in training "
        "data stops the survey: the key has to be withdrawn and the text cleaned first.",
        analogy="Photocopying a filing cabinet for the reading room without first taking out "
        "the payslips and the door codes.",
        learn_more=["pii-detection"],
    )
    config_defaults = {"good_share": 0.001, "bad_share": 0.05}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        records = corpus_of(ctx).records
        findings = dict.fromkeys(pii.TYPES, 0)
        with_type = dict.fromkeys(pii.TYPES, 0)
        examples: dict[str, list[str]] = {kind: [] for kind in pii.TYPES}
        flagged: list[int] = []
        for record in records:
            kinds = set()
            for finding in pii.find(record.text):
                findings[finding.kind] += 1
                kinds.add(finding.kind)
                shown = examples[finding.kind]
                if len(shown) < MASKED_EXAMPLES:
                    masked = pii.mask(finding.value)
                    if masked not in shown:
                        shown.append(masked)
            for kind in kinds:
                with_type[kind] += 1
            if kinds:
                flagged.append(record.index)
        record_share = len(flagged) / len(records)
        named = names_places_dates([record.text for record in records[:NAMED_RECORDS]])
        secrets = sum(findings[kind] for kind in pii.SECRET_TYPES)
        finetune = ctx.task.type is TaskType.FINETUNE
        present = [kind for kind in pii.TYPES if findings[kind]]
        advice = []
        if secrets:
            advice.append(
                "Withdraw every key and password that was found, at the service that issued "
                "it. Deleting the text does not make a leaked key safe."
            )
            advice.append("Then remove the secrets from the text, or the records that hold them.")
        if any(kind not in pii.SECRET_TYPES for kind in present):
            advice.append(
                "Decide for each kind of personal data whether the product needs it. Replace "
                "what it doesn't need by a placeholder such as [EMAIL], and check that you may "
                "use the rest for this purpose."
            )
        if findings["high_entropy_token"]:
            advice.append(
                "Look at the long random tokens. Some are harmless identifiers, and some are "
                "keys of a kind this check does not know by name."
            )
        listed = ", ".join(_counted(findings[kind], kind) for kind in present)
        summary = (
            f"{count(len(flagged), 'record')} of {len(records):,} ({percent(record_share)}) hold "
            f"personal data or secrets: {listed}."
            if flagged
            else f"No personal data or secret was found in the {len(records):,} records."
        )
        if secrets:
            summary += (
                " A secret in training data blocks the survey."
                if finetune
                else " A search system would hand these secrets to whoever finds the document."
            )
        return self.result(
            score=ramp(record_share, good=p["good_share"], bad=p["bad_share"]),
            severity=Severity.FAIL if secrets else None,
            blocking=finetune and secrets > 0,
            summary=summary,
            evidence={
                "n_records": len(records),
                "record_share": record_share,
                "n_records_with_findings": len(flagged),
                "findings_by_type": findings,
                "records_by_type": with_type,
                "n_secrets": secrets,
                "masked_examples": {kind: shown for kind, shown in examples.items() if shown},
                "record_indexes": flagged[:LISTED_RECORDS],
                "names_places_dates": named,
            },
            recommendations=advice,
        )
