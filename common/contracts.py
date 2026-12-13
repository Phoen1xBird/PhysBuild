from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import BinaryIO
from uuid import UUID


class CheckStatus(StrEnum):
    NOT_CHECKED = "not_checked"
    CHECKING = "checking"
    PASSED = "passed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True, kw_only=True)
class Upload:
    student_id: str
    assignment_id: str
    filename: str
    content_type: str
    size_bytes: int
    file: BinaryIO


@dataclass(frozen=True, slots=True, kw_only=True)
class Submission:
    submission_id: UUID
    artifact_id: UUID
    student_id: str
    assignment_id: str
    filename: str
    size_bytes: int
    submitted_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Registration:
    submission: Submission
    created: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class BuildReport:
    submission_id: UUID
    success: bool
    code: str
    details: str
    checked_at: datetime

    @property
    def status(self) -> CheckStatus:
        return CheckStatus.PASSED if self.success else CheckStatus.FAILED


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalysisState:
    status: CheckStatus = CheckStatus.NOT_CHECKED
    report: BuildReport | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmissionResult(Submission):
    status: CheckStatus
    report: BuildReport | None
    analysis_error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class AssignmentReport:
    submission_id: UUID
    student_id: str
    submitted_at: datetime
    status: CheckStatus
    success: bool | None


@dataclass(frozen=True, slots=True)
class AnalysisRequest:
    artifact_id: UUID


@dataclass(frozen=True, slots=True)
class AnalysisQuery:
    submission_ids: list[UUID]

