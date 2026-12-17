"""What Surveyor can do, as data (SPEC-00 R-00.35 to R-00.37). The CLI prints these models."""

from __future__ import annotations

from pydantic import BaseModel

from surveyor._version import __version__
from surveyor.core.check import Check, Explanation
from surveyor.core.errors import ErrorCode, InputError
from surveyor.core.evidence import JSONValue
from surveyor.core.registry import get_registry
from surveyor.core.task import SUPPORTED_TASKS, TASKS
from surveyor.report.models import SCHEMA_VERSION
from surveyor.scoring import load_rubric


class CheckInfo(BaseModel):
    id: str
    version: str
    category: str
    title: str
    applies_to: list[str]
    requires: list[str]
    blocking: bool
    explanation: Explanation
    investigate: list[str]
    config: dict[str, JSONValue]


class CheckList(BaseModel):
    checks: list[CheckInfo]


class TaskTypeInfo(BaseModel):
    type: str
    description: str
    required: list[str]
    optional: list[str]
    category_weights: dict[str, float]


class TaskList(BaseModel):
    tasks: list[TaskTypeInfo]


class VersionInfo(BaseModel):
    surveyor_version: str
    rubric_version: str
    report_schema_version: str


def list_checks() -> CheckList:
    return CheckList(checks=[_info(cls) for cls in get_registry()])


def explain_check(check_id: str) -> CheckInfo:
    cls = get_registry().get(check_id)
    if cls is None:
        raise InputError(
            f"No check has the ID {check_id!r}.",
            code=ErrorCode.UNKNOWN_CHECK,
            hint="Run 'surveyor checks list' to see every check ID.",
            details={"check_id": check_id},
        )
    return _info(cls)


def list_tasks() -> TaskList:
    rubric = load_rubric()
    return TaskList(
        tasks=[
            TaskTypeInfo(
                type=task.value,
                description=info.description
                if task in SUPPORTED_TASKS
                else f"{info.description} Not available in this version.",
                required=list(info.required),
                optional=list(info.optional),
                category_weights=rubric.for_task(task).categories,
            )
            for task, info in TASKS.items()
        ]
    )


def version_info() -> VersionInfo:
    return VersionInfo(
        surveyor_version=__version__,
        rubric_version=load_rubric().rubric_version,
        report_schema_version=SCHEMA_VERSION,
    )


def _info(cls: type[Check]) -> CheckInfo:
    return CheckInfo(
        id=cls.id,
        version=cls.version,
        category=cls.category,
        title=cls.title,
        applies_to=sorted(t.value for t in cls.applies_to),
        requires=sorted(cls.requires),
        blocking=cls.blocking,
        explanation=cls.explanation,
        investigate=list(cls.investigate),
        config=dict(cls.config_defaults),
    )
