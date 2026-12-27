"""quality.allowed_range: numbers that fall outside the limits the team has set."""

from __future__ import annotations

import pandas as pd

from surveyor.core.check import Check, CheckResult, Explanation
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import ramp
from surveyor.core.task import TaskType


@register_check
class AllowedRange(Check):
    # <family>.<name>. The family is one of: quality, target, coverage, info, cluster, ts, text.
    id = "quality.allowed_range"
    version = "1.0.0"  # raise it whenever the same data could get another score
    category = "quality"
    title = "Values inside the allowed limits"
    applies_to = frozenset({TaskType.ANY})
    requires = frozenset({"rows>=1"})
    blocking = False
    explanation = Explanation(
        what="Counts the rows where a number lies outside the limits your team has set for "
        "its column.",
        why="A value that cannot be true, such as a negative age, is an error of entry or of "
        "export. A model learns from it all the same.",
        bad_means="Many rows hold a value that your own rules say is impossible.",
        analogy="A bouncer with a guest list: whoever is not on the list is counted at the "
        "door, and nobody is turned away.",
    )
    # The keys a person may set under [checks."quality.allowed_range"], with their defaults.
    config_defaults = {"limits": {}, "bad_share": 0.05}  # noqa: RUF012

    def run(self, ctx: SurveyContext) -> CheckResult:
        params = self.params(ctx)
        limits = {
            name: bounds for name, bounds in params["limits"].items() if name in ctx.data.columns
        }
        if not limits:
            return self.skip("no limits are set for a column of this data")

        outside = pd.Series(False, index=ctx.data.index)
        columns = []
        for name, (low, high) in sorted(limits.items()):
            values = pd.to_numeric(ctx.data[name], errors="coerce")
            wrong = (values < low) | (values > high)  # a gap is not a value, so it is not counted
            outside |= wrong
            columns.append({"name": name, "low": low, "high": high, "n_outside": int(wrong.sum())})

        share = float(outside.mean())
        worst = max(columns, key=lambda c: (c["n_outside"], c["name"]))
        return self.result(
            # 1.0 when no row breaks a limit, 0.0 when `bad_share` of the rows or more do.
            score=ramp(share, good=0.0, bad=params["bad_share"]),
            summary=f"{int(outside.sum()):,} of {len(outside):,} rows hold a value outside its "
            f"limits; the most are in {worst['name']}."
            if share
            else "Every value lies inside its limits.",
            # Counts and column names only. Never the values themselves, and never a row.
            evidence={"share_outside": share, "n_outside": int(outside.sum()), "columns": columns},
            recommendations=[
                f"Look at where the values of {worst['name']} come from before you train on them."
            ]
            if share
            else [],
        )
