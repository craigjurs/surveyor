"""The check contract (SPEC-00 4.2, 4.3). Changing anything here is a MAJOR change."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from enum import Enum
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from surveyor.core.evidence import JSONValue, clean_evidence
from surveyor.core.scoring import severity_from_score
from surveyor.core.severity import Severity
from surveyor.core.task import TaskType

if TYPE_CHECKING:
    from surveyor.core.context import SurveyContext

__all__ = [
    "CATEGORIES",
    "FAMILIES",
    "Category",
    "Check",
    "CheckResult",
    "Explanation",
    "Requirement",
    "Severity",
]


class Category(str, Enum):
    """Check categories in report order (R-00.16)."""

    QUALITY = "quality"
    TARGET = "target"
    COVERAGE = "coverage"
    INFORMATION = "information"
    TEMPORAL = "temporal"
    TEXT = "text"
    OTHER = "other"


CATEGORIES: tuple[str, ...] = tuple(c.value for c in Category)
FAMILIES: tuple[str, ...] = (
    "meta",
    "quality",
    "target",
    "coverage",
    "info",
    "cluster",
    "ts",
    "text",
)

Requirement = str
"""``target``, ``time``, ``text``, ``numeric>=N``, ``categorical>=N`` or ``rows>=N``."""


class Explanation(BaseModel):
    """Plain-language text shown next to every result."""

    model_config = ConfigDict(frozen=True)

    what: str
    why: str
    bad_means: str
    analogy: str
    learn_more: list[str] = []


class CheckResult(BaseModel):
    check_id: str
    check_version: str
    category: str
    title: str
    score: float | None = Field(ge=0.0, le=1.0)
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    blocking: bool
    summary: str
    evidence: dict[str, JSONValue]
    recommendations: list[str]
    explanation: Explanation
    investigate: list[str] = []
    skipped_reason: str | None = None
    error: str | None = None
    runtime_s: float = 0.0

    @field_validator("evidence", mode="before")
    @classmethod
    def _clean_evidence(cls, value: Any) -> Any:
        return clean_evidence(value) if isinstance(value, Mapping) else value


class Check(ABC):
    """One self-contained test of the data. Subclass it and add ``@register_check``."""

    id: ClassVar[str]
    version: ClassVar[str]
    category: ClassVar[str]
    title: ClassVar[str]
    applies_to: ClassVar[frozenset[TaskType]]
    requires: ClassVar[frozenset[Requirement]]
    explanation: ClassVar[Explanation]
    blocking: ClassVar[bool] = False
    warns_only: ClassVar[bool] = False
    """The spec caps the severity at WARN. A very low score then does not keep the verdict from
    GO (SPEC-00 4.7 rule 7). The check sets the severity itself."""
    investigate: ClassVar[tuple[str, ...]] = ()
    config_defaults: ClassVar[Mapping[str, JSONValue]] = {}
    """Keys allowed under ``[checks."<id>"]`` with their defaults."""

    # Severity bands. The runner sets them from the configuration before it calls run().
    _pass_at: float = 0.80
    _warn_at: float = 0.50

    @abstractmethod
    def run(self, ctx: SurveyContext) -> CheckResult:
        """Return exactly one result. Never change ``ctx.data``."""

    def params(self, ctx: SurveyContext) -> dict[str, Any]:
        """This check's config keys: defaults overlaid with the user's values."""
        return {**self.config_defaults, **ctx.config.checks.get(self.id, {})}

    def result(
        self,
        *,
        score: float | None,
        summary: str,
        evidence: Mapping[str, Any],
        confidence: float = 1.0,
        recommendations: Sequence[str] = (),
        severity: Severity | None = None,
        blocking: bool | None = None,
    ) -> CheckResult:
        if blocking and not self.blocking:
            raise ValueError(f"{self.id} is not a blocking check, so no result of it can block")
        if score is not None:
            if math.isnan(score):
                raise ValueError(f"{self.id} produced a score that is not a number")
            score = min(1.0, max(0.0, float(score)))
        if severity is None:
            severity = (
                Severity.INFO
                if score is None
                else severity_from_score(score, self._pass_at, self._warn_at)
            )
        return self._build(
            score=score,
            severity=severity,
            confidence=min(1.0, max(0.0, float(confidence))),
            blocking=self.blocking if blocking is None else blocking,
            summary=summary,
            evidence=dict(evidence),
            recommendations=list(recommendations),
        )

    def info(self, *, summary: str, evidence: Mapping[str, Any]) -> CheckResult:
        """A result that only describes the data and has no score."""
        return self.result(score=None, summary=summary, evidence=evidence, severity=Severity.INFO)

    def skip(self, reason: str) -> CheckResult:
        return self._build(
            score=None,
            severity=Severity.SKIPPED,
            confidence=0.0,
            blocking=self.blocking,
            summary=f"Skipped: {reason}",
            evidence={},
            recommendations=[],
            skipped_reason=reason,
        )

    def _error(self, error: str) -> CheckResult:
        """Used by the runner when run() raises (R-00.13)."""
        return self._build(
            score=None,
            severity=Severity.ERROR,
            confidence=0.0,
            blocking=self.blocking,
            summary="This check failed to run.",
            evidence={},
            recommendations=[],
            error=error,
        )

    def _build(self, **fields: Any) -> CheckResult:
        return CheckResult(
            check_id=self.id,
            check_version=self.version,
            category=self.category,
            title=self.title,
            explanation=self.explanation,
            investigate=list(self.investigate),
            **fields,
        )
