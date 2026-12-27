"""Runs checks one after another and never lets one of them stop the survey (SPEC-00 3)."""

from __future__ import annotations

import logging
import time
import traceback
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from surveyor.core.check import Check, CheckResult
from surveyor.core.context import SurveyContext
from surveyor.core.evidence import redact_message
from surveyor.core.registry import Registry, applies

logger = logging.getLogger("surveyor.runner")

OTHER_TASK = "does not apply to task"
"""How the reason starts when a check is for another task."""
TABLE_ONLY = "reads rows of a table, and this survey is of text"
"""Why a check that is not made for text is left out of a text survey. Its frame holds the
kind, the source and the other fields of each record, which such a check misreads: every row
of plain texts looks like a copy of the first (proposal 0051)."""

OnStart = Callable[[str], None]
OnEnd = Callable[[CheckResult], None]


@dataclass(frozen=True)
class RunOutcome:
    results: list[CheckResult]
    n_selected: int
    """Checks that apply to the task: the base of the 25% error rule (SPEC-00 4.7)."""


class Runner:
    def __init__(
        self,
        registry: Registry,
        on_check_start: OnStart | None = None,
        on_check_end: OnEnd | None = None,
    ) -> None:
        self._registry = registry
        self._on_start = on_check_start
        self._on_end = on_check_end

    def run(self, ctx: SurveyContext) -> RunOutcome:
        config = ctx.config
        checks = self._registry.enabled(config.enabled, config.disabled)
        results = [self._run_one(cls, ctx) for cls in checks]
        return RunOutcome(results, sum(applies(cls, ctx.task.type) for cls in checks))

    def _run_one(self, cls: type[Check], ctx: SurveyContext) -> CheckResult:
        if self._on_start:
            self._on_start(cls.id)
        started = time.perf_counter()
        result = self._evaluate(cls, ctx)
        result = result.model_copy(update={"runtime_s": time.perf_counter() - started})
        if self._on_end:
            self._on_end(result)
        return result

    def _evaluate(self, cls: type[Check], ctx: SurveyContext) -> CheckResult:
        check = cls.__new__(cls)  # __init__ runs below, where a failure becomes an ERROR result
        check._pass_at, check._warn_at = ctx.config.pass_at, ctx.config.warn_at
        if not applies(cls, ctx.task.type):
            return check.skip(f"{OTHER_TASK} '{ctx.task.type.value}'")
        try:
            check.__init__()  # type: ignore[misc]
            if ctx.rows_are_text and "text" not in cls.requires:
                return check.skip(TABLE_ONLY)
            unmet = [r for r in sorted(cls.requires) if not ctx.meets(r)]
            if unmet:
                return check.skip(f"needs {_join(unmet)}")
            result = check.run(ctx)
            _verify(check, result)
            return result
        except Exception as exc:
            return check._error(self._describe(cls.id, exc, ctx))

    @staticmethod
    def _describe(check_id: str, exc: Exception, ctx: SurveyContext) -> str:
        try:
            message = str(exc)
            if ctx.config.privacy.redact_errors:
                message = redact_message(message, ctx.data)
        except Exception:  # an unreadable message must not stop the survey either
            message = "(message not available)"
        error = f"{type(exc).__name__}: {message}"
        logger.warning("Check %s failed with %s", check_id, type(exc).__name__)
        # Frames only: the standard traceback would repeat the unredacted message.
        frames = "".join(traceback.format_tb(exc.__traceback__))
        logger.debug("Check %s raised %s\n%s", check_id, error, frames)
        return error


def _verify(check: Check, result: object) -> None:
    if not isinstance(result, CheckResult):
        raise TypeError(f"run() returned {type(result).__name__}, not a CheckResult")
    if result.check_id != check.id:
        raise ValueError("run() returned a result for a different check")
    if result.blocking and not check.blocking:
        raise ValueError("run() returned a blocking result from a check that cannot block")


def _join(requirements: Sequence[str]) -> str:
    words = {"target": "a target column", "time": "a time column", "text": "a text column"}
    return ", ".join(words.get(r, r) for r in requirements)
