"""Score helpers and aggregation (SPEC-00 4.6, 4.7)."""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from enum import Enum
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from surveyor.core.severity import Severity

if TYPE_CHECKING:
    from surveyor.core.check import CheckResult

BLOCKING_CAP = 0.49
MAX_ERROR_SHARE = 0.25
GRADES: tuple[tuple[str, float], ...] = (("A", 0.90), ("B", 0.80), ("C", 0.65), ("D", 0.50))
GO_AT = 0.80
NO_GO_BELOW = 0.50
HOLD_BELOW = 0.30
"""One scored check below this keeps the verdict from being GO (SPEC-00 4.7, rule 7)."""


def ramp(x: float, good: float, bad: float, *, higher_is_better: bool = True) -> float:
    """1.0 at ``good``, 0.0 at ``bad``, linear between, clamped. Works in either direction.

    Equal anchors make a step at ``good``, which itself scores 1.0. They carry no direction, so
    ``higher_is_better`` gives it. It has no effect otherwise.
    """
    if math.isnan(x) or math.isnan(good) or math.isnan(bad):
        raise ValueError("ramp needs numbers, got NaN")
    if good == bad:
        return 1.0 if x == good or (x > good) == higher_is_better else 0.0
    if math.isinf(x):
        return 1.0 if (x > 0) == (good > bad) else 0.0
    return min(1.0, max(0.0, (x - bad) / (good - bad)))


def log_ramp(x: float, good: float, bad: float, *, higher_is_better: bool = True) -> float:
    """``ramp`` on log10. ``x <= 0`` counts as the limit towards zero."""
    if good <= 0 or bad <= 0:
        raise ValueError("log_ramp anchors must be positive")
    log_x = -math.inf if x <= 0 else math.log10(x) if math.isfinite(x) else x
    return ramp(log_x, math.log10(good), math.log10(bad), higher_is_better=higher_is_better)


def blend(parts: Sequence[tuple[float, float]]) -> float:
    """Weighted mean of ``(score, weight)`` pairs."""
    total = math.fsum(weight for _, weight in parts)
    if total <= 0 or any(weight < 0 for _, weight in parts):
        raise ValueError("blend needs weights that are not negative and do not sum to zero")
    return math.fsum(score * weight for score, weight in parts) / total


def worst(*scores: float | None) -> float:
    """The lowest score that is not None."""
    present = [s for s in scores if s is not None]
    if not present:
        raise ValueError("worst needs at least one score")
    return min(present)


def severity_from_score(score: float, pass_at: float = 0.80, warn_at: float = 0.50) -> Severity:
    if score >= pass_at:
        return Severity.PASS
    return Severity.WARN if score >= warn_at else Severity.FAIL


class Verdict(str, Enum):
    GO = "GO"
    CAUTION = "CAUTION"
    NO_GO = "NO-GO"
    INCOMPLETE = "INCOMPLETE"


class CategoryScore(BaseModel):
    score: float | None = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    n_checks: int = Field(ge=0, description="Checks with a score; only these count.")
    weight: float = Field(ge=0.0)


class OverallScore(BaseModel):
    score: float | None = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    grade: str | None
    verdict: Verdict
    blocking_failures: list[str]
    held_back_by: list[str] = Field(
        default=[], description="Checks with a very low score that turned a GO into CAUTION."
    )


class Rubric(BaseModel):
    """Weights for one task. Checks that are not listed weigh 1.0."""

    rubric_version: str
    categories: dict[str, float]
    checks: dict[str, float] = {}


def grade_from_score(score: float) -> str:
    return next((grade for grade, floor in GRADES if score >= floor), "F")


def aggregate(
    results: Iterable[CheckResult],
    rubric: Rubric,
    n_selected: int,
    warns_only: Collection[str] = (),
) -> tuple[dict[str, CategoryScore], OverallScore]:
    """Combine check results into category scores and one overall score (SPEC-00 4.7).

    ``n_selected`` is how many checks were selected for the task, the base of the error rule.
    ``warns_only`` holds the ids of the checks that their spec caps at WARN: a very low score of
    one of them does not keep the verdict from GO.
    """
    results = list(results)
    by_category: dict[str, list[CheckResult]] = {name: [] for name in rubric.categories}
    for result in results:
        by_category.setdefault(result.category, []).append(result)

    categories = {
        name: _category_score(members, rubric.checks, rubric.categories.get(name, 0.0))
        for name, members in by_category.items()
    }

    present = [c for c in categories.values() if c.score is not None and c.weight > 0]
    score: float | None = None
    confidence = 0.0
    if present:
        score = blend([(c.score, c.weight) for c in present if c.score is not None])
        coverage = math.fsum(c.weight for c in present) / math.fsum(rubric.categories.values())
        confidence = min(1.0, blend([(c.confidence, c.weight) for c in present]) * coverage)

    blocking = [r.check_id for r in results if r.blocking and r.severity is Severity.FAIL]
    if blocking and score is not None:
        score = min(score, BLOCKING_CAP)

    n_errors = sum(r.severity is Severity.ERROR for r in results)
    held_back_by: list[str] = []
    grade: str | None
    if n_errors > MAX_ERROR_SHARE * n_selected:
        grade, verdict = None, Verdict.INCOMPLETE
    elif blocking:
        grade, verdict = "F", Verdict.NO_GO
    elif score is None:  # nothing was scored (rule 9)
        grade, verdict = None, Verdict.INCOMPLETE
    else:
        grade = grade_from_score(score)
        if score >= GO_AT:
            held_back_by = [
                r.check_id for r in results if _counts(r, rubric) and _very_low(r, warns_only)
            ]
            verdict = Verdict.CAUTION if held_back_by else Verdict.GO
        else:
            verdict = Verdict.NO_GO if score < NO_GO_BELOW else Verdict.CAUTION

    overall = OverallScore(
        score=score,
        confidence=confidence,
        grade=grade,
        verdict=verdict,
        blocking_failures=blocking,
        held_back_by=held_back_by,
    )
    return categories, overall


def _very_low(result: CheckResult, warns_only: Collection[str]) -> bool:
    """A very low score. A check that its spec stops at a warning does not hold a GO back,
    whatever its score, unless it failed all the same (proposal 0035)."""
    if result.score is None or result.score >= HOLD_BELOW:
        return False
    return result.check_id not in warns_only or result.severity is Severity.FAIL


def _counts(result: CheckResult, rubric: Rubric) -> bool:
    """Whether the score has any weight in the overall score."""
    in_category = rubric.categories.get(result.category, 0.0)
    return in_category > 0 and rubric.checks.get(result.check_id, 1.0) > 0


def _category_score(
    members: Sequence[CheckResult], check_weights: Mapping[str, float], weight: float
) -> CategoryScore:
    eligible = [(r, check_weights.get(r.check_id, 1.0)) for r in members if r.score is not None]
    if not eligible or math.fsum(w for _, w in eligible) <= 0:
        return CategoryScore(score=None, confidence=0.0, n_checks=len(eligible), weight=weight)
    return CategoryScore(
        score=min(1.0, blend([(r.score, w) for r, w in eligible if r.score is not None])),
        confidence=min(1.0, blend([(r.confidence, w) for r, w in eligible])),
        n_checks=len(eligible),
        weight=weight,
    )
