from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from common.contracts import CheckStatus


class ErrorCode(StrEnum):
    INVALID_REQUEST = "INVALID_REQUEST"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    SUBMISSION_NOT_FOUND = "SUBMISSION_NOT_FOUND"
    ARTIFACT_NOT_FOUND = "ARTIFACT_NOT_FOUND"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    UPLOAD_IN_PROGRESS = "UPLOAD_IN_PROGRESS"
    ANALYSIS_IN_PROGRESS = "ANALYSIS_IN_PROGRESS"
    ANALYSIS_CONFLICT = "ANALYSIS_CONFLICT"
    STORAGE_UNAVAILABLE = "STORAGE_UNAVAILABLE"
    STORAGE_TIMEOUT = "STORAGE_TIMEOUT"
    STORE_UNAVAILABLE = "STORE_UNAVAILABLE"
    STORE_TIMEOUT = "STORE_TIMEOUT"
    ANALYZE_UNAVAILABLE = "ANALYZE_UNAVAILABLE"
    ANALYZE_TIMEOUT = "ANALYZE_TIMEOUT"
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
    BAD_UPSTREAM_RESPONSE = "BAD_UPSTREAM_RESPONSE"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrorBody:
    code: ErrorCode
    message: str
    stage: str | None = None
    retryable: bool = False
    submission_id: UUID | None = None
    status: CheckStatus | None = None


class UseCaseError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        stage: str | None = None,
        retryable: bool = False,
        submission_id: UUID | None = None,
        status: CheckStatus | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.stage = stage
        self.retryable = retryable
        self.submission_id = submission_id
        self.status = status

    def body(self) -> ErrorBody:
        return ErrorBody(
            code=self.code,
            message=str(self),
            stage=self.stage,
            retryable=self.retryable,
            submission_id=self.submission_id,
            status=self.status,
        )

