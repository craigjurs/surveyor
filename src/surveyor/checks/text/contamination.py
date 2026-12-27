"""text.contamination: test records that are also in the training data (SPEC-06 4.5.9)."""

from __future__ import annotations

import numpy as np

from surveyor.checks._common import count, percent
from surveyor.checks.text._shared import MINHASH_STREAM, TASKS, corpus_of, examples, near_copies
from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.severity import Severity
from surveyor.text import minhash


@register_check
class Contamination(Check):
    id = "text.contamination"
    version = "1.0.0"
    investigate = ("text-contamination",)
    category = "text"
    title = "Test records found in the training data"
    applies_to = TASKS
    requires = frozenset({"text"})
    explanation = Explanation(
        what="Compares the set you will test with against the corpus, and counts the test "
        "records that are in the corpus too, word for word or nearly.",
        why="A test measures what a model can do with something new. A question it has seen "
        "with its answer measures memory, and the score comes out higher than real use will.",
        bad_means="Part of the test set is in the training data, so the test score will "
        "flatter the model.",
        analogy="An exam whose questions were handed out as homework the week before.",
        learn_more=["contamination"],
    )
    config_defaults = {"good_share": 0.0, "bad_share": 0.05}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        p = self.params(ctx)
        corpus = corpus_of(ctx)
        if corpus.eval_records is None:
            return self.skip(
                "needs the set you will test with (eval_data=... in Python, --eval on the "
                "command line)"
            )
        tested = [r.text for r in corpus.eval_records]
        if not tested:
            return self.skip("the evaluation set is empty")
        ours = near_copies(ctx)
        sig, empty = minhash.signatures(tested, ctx.rng_for(MINHASH_STREAM))
        threshold = ctx.config.genai.near_dup_jaccard
        near = minhash.matches(ours.signatures, ours.empty, sig, empty, threshold)
        pairs = zip(corpus.records, ours.empty, strict=True)
        known = {minhash.text_hash(r.text) for r, e in pairs if not e}
        exact = np.array(
            [not e and minhash.text_hash(t) in known for t, e in zip(tested, empty, strict=True)]
        )
        found = near | exact
        share = float(found.mean())
        return self.result(
            score=ramp(share, good=p["good_share"], bad=p["bad_share"]),
            severity=Severity.FAIL if share > p["bad_share"] else None,
            summary=f"{count(int(found.sum()), 'test record')} of {len(tested):,} "
            f"({percent(share)}) {'is' if found.sum() == 1 else 'are'} also in the corpus: "
            f"{int(exact.sum()):,} word for word and {int((found & ~exact).sum()):,} nearly."
            if found.any()
            else f"None of the {len(tested):,} test records is in the corpus.",
            evidence={
                "n_eval_records": len(tested),
                "contaminated_share": share,
                "n_contaminated": int(found.sum()),
                "n_exact": int(exact.sum()),
                "n_near": int((found & ~exact).sum()),
                "near_dup_jaccard": threshold,
                "eval_indexes": examples(found),
            },
            recommendations=[
                "Remove the matching records from the training data, or from the test set, "
                "before you trust a test score.",
                "Split by source (document, author, customer) and not by row, so that the two "
                "sets can't share a passage again.",
            ]
            if found.any()
            else [],
        )
