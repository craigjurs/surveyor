"""text.finetune_format: the form of training examples (SPEC-06 4.5.7)."""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import corpus_of, examples
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.core.task import TaskType

_PLACEHOLDER = re.compile(r"\{\{?\s*\w+\s*\}?\}|<PLACEHOLDER>")
_SPECIAL = re.compile(r"<\|endoftext\|>|<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]|</s>")
_REFUSAL = re.compile(
    r"as an ai language model|as an ai assistant|i cannot help with|i can(?:'|\u2019)t help with|"
    r"i(?:'|\u2019)m sorry,? but i can(?:'|\u2019)?t|i am sorry,? but i cannot|"
    r"i(?:'|\u2019)m unable to (?:help|assist)|i cannot assist with",
    re.IGNORECASE,
)
ROLES = ("system", "user", "assistant")
RATIO_QUANTILES = (5, 25, 50, 75, 95)
PROBLEMS = (
    "missing_prompt",
    "missing_response",
    "invalid_roles",
    "empty_messages",
    "unknown_roles",
    "placeholders",
    "special_tokens",
)


def chat_problems(messages: Any) -> set[str]:
    """What is wrong with the turns of one chat: an optional system message first, then user
    and assistant in turn, ending with the assistant."""
    if not messages:
        return {"invalid_roles"}
    found = set()
    roles = [str(m.get("role", "")) for m in messages]
    if any(role not in ROLES for role in roles):
        found.add("unknown_roles")
    if any(not str(m.get("content") or "").strip() for m in messages):
        found.add("empty_messages")
    turns = roles[1:] if roles[0] == "system" else roles
    expected = ["user", "assistant"] * (len(turns) // 2 + 1)
    if not turns or len(turns) % 2 or turns != expected[: len(turns)]:
        found.add("invalid_roles")
    return found


@register_check
class FinetuneFormat(Check):
    id = "text.finetune_format"
    version = "1.0.0"
    investigate = ("text-format",)
    category = "text"
    title = "Form of the training examples"
    applies_to = frozenset({TaskType.FINETUNE})
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Checks that every example has a prompt and a response, that the turns of a chat "
        "come in the right order, that no template was left unfilled, and how many responses "
        "are refusals.",
        why="Fine-tuning copies the form of the examples as faithfully as their content. A "
        "response that is a refusal teaches refusing. A leftover {name} teaches the model to "
        "write {name}.",
        bad_means="A share of the examples is malformed, or teaches the model to refuse.",
        analogy="Training a new colleague from old tickets. If a tenth of them end with 'not "
        "my department', that is one of the things the colleague learns to say.",
        learn_more=["finetune-format"],
    )
    config_defaults = {  # noqa: RUF012
        "bad_good": 0.005,
        "bad_bad": 0.10,
        "refusal_good": 0.02,
        "refusal_bad": 0.20,
    }

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        corpus = corpus_of(ctx)
        records = corpus.records
        flags = {name: np.zeros(len(records), dtype=bool) for name in PROBLEMS}
        refusal = np.zeros(len(records), dtype=bool)
        for i, record in enumerate(records):
            if record.kind == "pair":
                flags["missing_prompt"][i] = not (record.prompt or "").strip()
                flags["missing_response"][i] = not (record.response or "").strip()
            elif record.kind == "chat":
                for problem in chat_problems(record.messages):
                    flags[problem][i] = True
            flags["placeholders"][i] = bool(_PLACEHOLDER.search(record.text))
            flags["special_tokens"][i] = bool(_SPECIAL.search(record.text))
            refusal[i] = bool(_REFUSAL.search(record.answer))
        bad = np.logical_or.reduce(list(flags.values()))
        bad_share, refusal_share = float(bad.mean()), float(refusal.mean())
        counts = {name: int(found.sum()) for name, found in flags.items()}
        evidence: dict[str, Any] = {
            "n_records": len(records),
            "kinds": corpus.kind_counts(),
            "bad_share": bad_share,
            "n_bad": int(bad.sum()),
            "by_problem": counts,
            "refusal_share": refusal_share,
            "n_refusals": int(refusal.sum()),
            "example_indexes": examples(bad),
            "refusal_indexes": examples(refusal),
        }
        pairs = [i for i, r in enumerate(records) if r.kind == "pair" and (r.prompt or "").strip()]
        if pairs:
            from surveyor.text.tokens import count_tokens

            asked, _ = count_tokens([records[i].prompt or "" for i in pairs])
            answered = corpus.answer_tokens()[pairs]
            ratio = answered / np.maximum(asked, 1)
            evidence["response_to_prompt_tokens"] = {
                f"p{q}": float(v)
                for q, v in zip(RATIO_QUANTILES, np.percentile(ratio, RATIO_QUANTILES), strict=True)
            }
        advice = []
        if counts["missing_prompt"] or counts["missing_response"]:
            advice.append("Remove the examples without a prompt or without a response.")
        if counts["invalid_roles"] or counts["unknown_roles"] or counts["empty_messages"]:
            advice.append(
                "Repair the chats: an optional system message, then user and assistant in "
                "turn, ending with the assistant, and no empty message."
            )
        if counts["placeholders"]:
            advice.append(
                "Fill or remove the placeholders such as {name}. Check a few first: curly "
                "braces are also part of code and JSON."
            )
        if counts["special_tokens"]:
            advice.append(
                "Remove control tokens such as <|endoftext|> or [INST] from the text. The "
                "training tool adds its own."
            )
        if refusal_share > p["refusal_good"]:
            advice.append(
                "Read the refusals. Keep the ones the product should give, and remove the rest."
            )
        worst = max(counts, key=lambda name: counts[name])
        return self.result(
            score=blend(
                [
                    (ramp(bad_share, good=p["bad_good"], bad=p["bad_bad"]), 0.7),
                    (ramp(refusal_share, good=p["refusal_good"], bad=p["refusal_bad"]), 0.3),
                ]
            ),
            summary=(
                f"{count(int(bad.sum()), 'example')} of {len(records):,} ({percent(bad_share)}) "
                f"{'has' if bad.sum() == 1 else 'have'} a problem of form, most often "
                f"{worst.replace('_', ' ')}."
                if bad.any()
                else f"All {len(records):,} examples are well formed."
            )
            + f" {percent(refusal_share)} of the responses are refusals.",
            evidence=evidence,
            recommendations=advice,
        )
