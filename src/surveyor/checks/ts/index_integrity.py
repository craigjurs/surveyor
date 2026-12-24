"""ts.index_integrity: can the time column be read, and is it regular?"""

from __future__ import annotations

from surveyor.checks._common import count, percent
from surveyor.checks.ts._shared import FORECASTING, REQUIRES
from surveyor.core.check import Check, CheckResult, Explanation, Severity
from surveyor.core.context import SurveyContext
from surveyor.core.registry import register_check
from surveyor.core.scoring import blend, ramp
from surveyor.timeseries.panel import MIN_TIMES, build_panel

MAX_UNPARSEABLE = 0.20


@register_check
class IndexIntegrity(Check):
    id = "ts.index_integrity"
    version = "1.0.0"
    investigate = ("time-index-repair",)
    category = "temporal"
    title = "Time index"
    applies_to = FORECASTING
    requires = REQUIRES
    blocking = True
    explanation = Explanation(
        what="Reads the time column and counts what a forecasting model can't use as it is: "
        "times that can't be read, two rows for the same time in the same series, and steps "
        "that don't fit the frequency.",
        why="A forecast is a statement about the next step. If the steps are of uneven length "
        "or a moment appears twice, 'the next step' has no clear meaning.",
        bad_means="The time column needs repair before any forecasting model is fitted.",
        analogy="A diary with torn pages, two entries for the same day and no fixed rhythm: you "
        "can't say what 'tomorrow' refers to.",
        learn_more=["frequency-and-seasonality"],
    )

    def run(self, ctx: SurveyContext) -> CheckResult:
        panel = build_panel(ctx)
        n = max(panel.n_rows, 1)
        unparseable = panel.n_unparseable / n
        duplicates = panel.n_duplicate_rows / max(panel.n_rows - panel.n_unparseable, 1)
        irregular = panel.n_irregular_steps / panel.n_steps if panel.n_steps else 0.0
        evidence = {
            "unparseable_rate": unparseable,
            "n_unparseable": panel.n_unparseable,
            "duplicate_timestamp_rate": duplicates,
            "n_duplicate_rows": panel.n_duplicate_rows,
            "irregular_rate": irregular,
            "n_irregular_steps": panel.n_irregular_steps,
            "n_valid_timestamps": panel.n_times,
            "dst_suspect": panel.dst_suspect,
            "season_length_from": panel.season_from,
            **panel.evidence(),
        }
        if unparseable > MAX_UNPARSEABLE or panel.n_times < MIN_TIMES:
            if unparseable > MAX_UNPARSEABLE:
                summary = f"{percent(unparseable)} of the times can't be read as a date or a step."
            else:
                summary = f"Only {count(panel.n_times, 'valid time')}: too few for a series."
            return self.result(
                score=0.0,
                severity=Severity.FAIL,
                blocking=True,
                summary=summary,
                evidence=evidence,
                recommendations=[
                    f"Fix the format of the time column {ctx.task.time!r}, or choose another "
                    "column, and survey again."
                ],
            )
        score = blend([(ramp(duplicates, 0.0, 0.05), 0.5), (ramp(irregular, 0.01, 0.20), 0.5)])
        problems, advice = [], []
        if panel.n_unparseable:
            problems.append(f"{count(panel.n_unparseable, 'time')} can't be read")
            advice.append("Look at the rows whose time can't be read. They are left out.")
        if panel.n_duplicate_rows:
            problems.append(
                f"{count(panel.n_duplicate_rows, 'row')} share their time with another row"
                + (" of the same series" if panel.is_panel else "")
            )
            advice.append(
                "Decide what two rows for one time mean: a correction, two sources, or a "
                "missing series ID. The later checks use their mean."
            )
        if panel.n_irregular_steps:
            problems.append(
                f"{count(panel.n_irregular_steps, 'step')} of {panel.n_steps:,} "
                f"{'does' if panel.n_irregular_steps == 1 else 'do'} not fit the frequency"
            )
            advice.append(
                "Bring the times onto one grid, for example by resampling to the frequency."
            )
        if panel.dst_suspect:
            advice.append(
                "One hour is missing and one is repeated every year. That is what clocks that "
                "change for summer time leave behind: store the times in UTC."
            )
        if panel.frequency.irregular:
            advice.append(
                "No calendar frequency fits. The most common step is used: name the frequency "
                "in the task if you know it."
            )
        steps = f"Frequency {panel.frequency.label}"
        if panel.m > 1:
            steps += f", season of {panel.m}"
        return self.result(
            score=score,
            blocking=False,
            summary=f"{steps}. "
            + (
                f"{'; '.join(problems)}."
                if problems
                else "The times are readable, in step and without repeats."
            ),
            evidence=evidence,
            recommendations=advice,
        )
