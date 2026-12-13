import logging
from contextlib import AbstractContextManager
from dataclasses import dataclass
from time import monotonic
from typing import BinaryIO, Protocol
from uuid import UUID

from analyze.core.inspection import Inspection, InspectionRule
from common.contracts import AnalysisState, BuildReport
from common.errors import ErrorCode, UseCaseError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AnalysisClaim:
    submission_id: UUID
    token: str


@dataclass(frozen=True, slots=True)
class DownloadedArtifact:
    filename: str
    file: BinaryIO
    size_bytes: int


class ReportRepository(Protocol):
    def claim(self, submission_id: UUID, artifact_id: UUID) -> BuildReport | AnalysisClaim: ...

    def finish(self, claim: AnalysisClaim, result: Inspection) -> BuildReport: ...

    def release(self, claim: AnalysisClaim) -> None: ...

    def states(self, submission_ids: list[UUID]) -> dict[UUID, AnalysisState]: ...


class ArtifactReader(Protocol):
    def download(
        self, artifact_id: UUID, deadline: float
    ) -> AbstractContextManager[DownloadedArtifact]: ...


def analysis_timeout() -> UseCaseError:
    return UseCaseError(
        ErrorCode.ANALYZE_TIMEOUT, "Истёк срок проверки", stage="analyze", retryable=True
    )


class AnalyzeSubmissions:
    def __init__(
        self,
        repository: ReportRepository,
        artifacts: ArtifactReader,
        timeout_seconds: float,
        *,
        inspection_rule: InspectionRule,
    ) -> None:
        self.repository = repository
        self.artifacts = artifacts
        self.timeout_seconds = timeout_seconds
        self.inspection_rule = inspection_rule

    def check(self, submission_id: UUID, artifact_id: UUID) -> BuildReport:
        claim = self.repository.claim(submission_id, artifact_id)
        if isinstance(claim, BuildReport):
            return claim

        deadline = monotonic() + self.timeout_seconds
        try:
            with self.artifacts.download(artifact_id, deadline) as artifact:
                result = self.inspection_rule(artifact.filename, artifact.file, artifact.size_bytes)
            if monotonic() >= deadline:
                raise analysis_timeout()
            return self.repository.finish(claim, result)
        except Exception:
            try:
                self.repository.release(claim)
            except Exception:
                logger.exception("Could not release analysis claim %s", submission_id)
            raise

    def states(self, submission_ids: list[UUID]) -> dict[UUID, AnalysisState]:
        return self.repository.states(submission_ids)

