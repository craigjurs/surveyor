"""text.duplicates: copies and near copies of a record (SPEC-06 4.5.3)."""

from __future__ import annotations

from typing import Any

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import MINHASH_STREAM, TASKS, corpus_of, near_copies
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType
from surveyor.text import minhash

CONFLICT_BELOW = 0.5
SHOWN_GROUPS = 10
SHOWN_MEMBERS = 10


@register_check
class TextDuplicates(Check):
    id = "text.duplicates"
    version = "1.0.0"
    investigate = ("text-duplicates",)
    category = "text"
    title = "Copies and near copies"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Counts records whose text repeats an earlier record, word for word or with a few "
        "words changed. For pairs it also finds one prompt with answers that disagree.",
        why="A model sees a copied example twice and leans towards it. A search system returns "
        "five copies of one page and no room is left for a second opinion. And a copy that "
        "lands in the test set makes the test easier than real use.",
        bad_means="A large part of the corpus says the same thing again. It holds less than "
        "its size suggests.",
        analogy="A choir where a third of the singers hold the same sheet. It is louder on "
        "that one line, and it knows no more songs.",
        learn_more=["minhash-lsh"],
    )
    config_defaults = {"good_share": 0.01, "bad_share": 0.15}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        records = corpus_of(ctx).records
        found = near_copies(ctx)
        n = len(records)
        exact_share = float(found.exact_extra.mean())
        near_share = float(found.near_extra.mean())
        groups = found.clusters.groups()
        conflicts = _conflicting_prompts(ctx) if ctx.task.type is TaskType.FINETUNE else None
        total = exact_share + near_share
        evidence = {
            "n_records": n,
            "exact_share": exact_share,
            "near_share": near_share,
            "n_exact": int(found.exact_extra.sum()),
            "n_near": int(found.near_extra.sum()),
            "near_dup_jaccard": ctx.config.genai.near_dup_jaccard,
            "n_groups": len(groups),
            "largest_groups": [
                {"size": len(members), "member_indexes": members[:SHOWN_MEMBERS]}
                for members in list(groups.values())[:SHOWN_GROUPS]
            ],
        }
        advice = []
        if total > p["good_share"]:
            advice.append(
                "Keep one record of each group, unless every copy is a real, separate event."
            )
            advice.append("Keep the members of a group on the same side of a train and test split.")
        if ctx.task.type is TaskType.RAG and groups:
            advice.append(
                "Near copies among documents are often versions of one document. Keep the "
                "current one, or the search will return the old ones too."
            )
        summary = (
            f"{count(int(found.exact_extra.sum()), 'record')} ({percent(exact_share)}) repeat an "
            f"earlier record word for word and {int(found.near_extra.sum()):,} more "
            f"({percent(near_share)}) nearly so, in {count(len(groups), 'group')}."
            if total
            else f"None of the {n:,} records repeats another."
        )
        if conflicts is not None:
            evidence["conflicting_prompts"] = conflicts["n_prompts"]
            evidence["conflicting_prompt_records"] = conflicts["n_records"]
            evidence["conflicting_prompt_indexes"] = conflicts["indexes"]
            if conflicts["n_prompts"]:
                summary += (
                    f" {count(conflicts['n_prompts'], 'prompt')} "
                    f"{'has' if conflicts['n_prompts'] == 1 else 'have'} answers that disagree."
                )
                advice.append(
                    "Where one prompt has two different answers, decide which is right. A model "
                    "trained on both learns to hesitate."
                )
        return self.result(
            score=ramp(total, good=p["good_share"], bad=p["bad_share"]),
            summary=summary,
            evidence=evidence,
            recommendations=advice,
        )


def _conflicting_prompts(ctx: SurveyContext) -> dict[str, Any]:
    """Prompts that repeat word for word with responses that share less than half of their
    five-word runs."""
    by_prompt: dict[bytes, list[int]] = {}
    for record in corpus_of(ctx).records:
        if record.kind == "pair" and (record.prompt or "").strip():
            by_prompt.setdefault(minhash.text_hash(record.prompt or ""), []).append(record.index)
    repeated = [members for members in by_prompt.values() if len(members) > 1]
    if not repeated:
        return {"n_prompts": 0, "n_records": 0, "indexes": []}
    records = corpus_of(ctx).records
    positions = [i for members in repeated for i in members]
    sig, _ = minhash.signatures(
        [records[i].response or "" for i in positions], ctx.rng_for(MINHASH_STREAM)
    )
    place = {index: row for row, index in enumerate(positions)}
    n_prompts, involved = 0, []
    for members in repeated:
        rows = sig[[place[i] for i in members]]
        agree = (rows[:, None, :] == rows[None, :, :]).mean(axis=2)
        if float(np.min(agree)) < CONFLICT_BELOW:
            n_prompts += 1
            involved.extend(members)
    return {"n_prompts": n_prompts, "n_records": len(involved), "indexes": involved[:20]}
