"""Surveyor surveys a dataset before someone builds a model on it."""

from surveyor import io, skills
from surveyor._version import __version__
from surveyor.api import survey
from surveyor.config import SurveyConfig
from surveyor.core.task import TaskSpec
from surveyor.describe import explain_check as explain
from surveyor.describe import list_checks, version_info
from surveyor.describe import list_tasks as tasks
from surveyor.profile import profile_data
from surveyor.report.diff import diff
from surveyor.report.digest import digest
from surveyor.report.models import Report, report_schema

# One function for each command (SPEC-09 R-09.21). ``surveyor.skills`` holds the skill commands.
__all__ = [
    "Report",
    "SurveyConfig",
    "TaskSpec",
    "__version__",
    "diff",
    "digest",
    "explain",
    "io",
    "list_checks",
    "profile_data",
    "report_schema",
    "skills",
    "survey",
    "tasks",
    "version_info",
]
