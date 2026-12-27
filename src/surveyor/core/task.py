"""Task types and the task declaration (SPEC-02 4.1)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskType(str, Enum):
    ANY = "any"
    CLASSIFICATION = "classification"
    REGRESSION = "regression"
    CLUSTERING = "clustering"
    REPRESENTATION = "representation"
    FORECASTING = "forecasting"
    FINETUNE = "finetune"
    RAG = "rag"


class TaskSpec(BaseModel):
    """What the user plans to build (SPEC-02 4.1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: TaskType = TaskType.ANY
    subtype: str | None = None
    """``binary`` or ``multiclass``. Surveyor sets it from the target."""
    target: str | None = None
    time: str | None = None
    groups: list[str] = []
    """Columns that say which rows belong together, such as a customer or store ID."""
    horizon: int | None = Field(default=None, ge=1)
    """Forecasting: how many steps ahead."""
    frequency: str | None = None
    """Forecasting: the step between two observations, such as ``D`` or ``MS``. Surveyor infers
    it from the time column when it is not given."""
    season_length: int | None = Field(default=None, ge=1)
    """Forecasting: observations in one season. Surveyor sets it from the frequency, or from
    ``[timeseries] season_length``."""
    season_length_from: Literal["task", "config", "frequency", "detected"] | None = None
    """Where the season length came from. Surveyor fills it in."""
    text: str | list[str] | None = None
    """Text tasks: the field that holds the text. More than one are joined."""
    prompt: str | None = None
    """Fine-tuning: the field with the prompt of a pair. Surveyor tries ``prompt``,
    ``instruction``, ``input`` and ``question`` when it is not given."""
    response: str | None = None
    """Fine-tuning: the field with the response of a pair. Surveyor tries ``response``,
    ``output``, ``completion`` and ``answer`` when it is not given."""
    positive_label: str | None = None
    notes: str | None = None

    @field_validator("groups", mode="before")
    @classmethod
    def _one_group(cls, value: Any) -> Any:
        return [value] if isinstance(value, str) else [] if value is None else value

    @field_validator("positive_label", mode="before")
    @classmethod
    def _label_as_text(cls, value: Any) -> Any:
        return value if value is None else str(value)

    def columns(self) -> list[tuple[str, str]]:
        """``(role, column name)`` for every column the task names."""
        text = [self.text] if isinstance(self.text, str) else self.text or []
        named = [("target", self.target), ("time", self.time)]
        named += [("group", g) for g in self.groups] + [("text", t) for t in text]
        return [(role, name) for role, name in named if name is not None]


@dataclass(frozen=True)
class TaskInfo:
    description: str
    required: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()


# Fields follow SPEC-02 4.1. `surveyor tasks` prints this table.
TASKS: dict[TaskType, TaskInfo] = {
    TaskType.ANY: TaskInfo(
        "No task declared: only checks that suit every dataset run.",
        optional=("target", "time", "text"),
    ),
    TaskType.CLASSIFICATION: TaskInfo(
        "Predict which class a row belongs to.",
        required=("target",),
        optional=("time", "groups", "positive_label", "notes"),
    ),
    TaskType.REGRESSION: TaskInfo(
        "Predict a number for each row.",
        required=("target",),
        optional=("time", "groups", "notes"),
    ),
    TaskType.CLUSTERING: TaskInfo(
        "Find natural groups of similar rows without a target.",
        optional=("time", "groups", "notes"),
    ),
    TaskType.REPRESENTATION: TaskInfo(
        "Learn a compact description of the rows, such as components or embeddings.",
        optional=("time", "groups", "notes"),
    ),
    TaskType.FORECASTING: TaskInfo(
        "Predict future values of one or more time series.",
        required=("target", "time", "horizon"),
        optional=("groups", "frequency", "notes"),
    ),
    TaskType.FINETUNE: TaskInfo(
        "Fine-tune a language model on text examples.",
        optional=("text", "prompt", "response", "notes"),
    ),
    TaskType.RAG: TaskInfo(
        "Search a set of documents to ground a language model's answers.",
        optional=("text", "notes"),
    ),
}

SUPPORTED_TASKS: frozenset[TaskType] = frozenset(
    {
        TaskType.ANY,
        TaskType.CLASSIFICATION,
        TaskType.REGRESSION,
        TaskType.CLUSTERING,
        TaskType.REPRESENTATION,
        TaskType.FORECASTING,
        TaskType.FINETUNE,
        TaskType.RAG,
    }
)
"""Task types that `survey()` accepts in this version."""

TEXT_TASKS: frozenset[TaskType] = frozenset({TaskType.FINETUNE, TaskType.RAG})
"""Tasks whose data is a corpus of text and not a table."""
