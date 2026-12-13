from collections.abc import AsyncGenerator
from dataclasses import asdict, dataclass
from typing import Protocol
from uuid import UUID

from common.contracts import (
    AnalysisState,
    AssignmentReport,
    BuildReport,
    CheckStatus,
    Registration,
    Submission,
    SubmissionResult,
    Upload,
)
from common.errors import ErrorCode, UseCaseError

ANALYZE_OUTAGE_CODES = frozenset({ErrorCode.ANALYZE_UNAVAILABLE, ErrorCode.ANALYZE_TIMEOUT})


class StorePort(Protocol):
    async def register(self, key: str, upload: Upload) -> Registration: ...

    async def get(self, submission_id: UUID) -> Submission: ...

    async def for_assignment(self, assignment_id: str) -> list[Submission]: ...


class AnalyzePort(Protocol):
    async def check(self, submission_id: UUID, artifact_id: UUID) -> BuildReport: ...

    async def state(self, submission_id: UUID) -> AnalysisState: ...

    async def states(self, submission_ids: list[UUID]) -> dict[UUID, AnalysisState]: ...


@dataclass(frozen=True, slots=True)
class Stored:
    submission_id: UUID
    artifact_id: UUID


@dataclass(frozen=True, slots=True)
class Checking:
    submission_id: UUID


@dataclass(frozen=True, slots=True)
class Completed:
    result: SubmissionResult
    created: bool


Flow = AsyncGenerator[Stored | Checking | Completed, None]


class Submissions:
    def __init__(self, store: StorePort, analyze: AnalyzePort) -> None:
        self.store = store
        self.analyze = analyze

    async def submit(self, key: str, upload: Upload) -> Flow:
        registration = await self.store.register(key, upload)
        async for event in self._check(
            registration.submission, created=registration.created, allow_unchecked=True
        ):
            yield event

    async def retry(self, submission_id: UUID) -> Flow:
        submission = await self.store.get(submission_id)
        async for event in self._check(submission, created=False, allow_unchecked=False):
            yield event

    async def _check(self, submission: Submission, *, created: bool, allow_unchecked: bool) -> Flow:
        submission_id = submission.submission_id
        yield Stored(submission_id, submission.artifact_id)
        yield Checking(submission_id)
        analysis_error = None
        try:
            report = await self.analyze.check(submission_id, submission.artifact_id)
        except UseCaseError as error:
            if not allow_unchecked or error.code not in ANALYZE_OUTAGE_CODES:
                error.submission_id = submission_id
                raise
            report = None
            analysis_error = error.code
        yield Completed(
            SubmissionResult(
                **asdict(submission),
                status=report.status if report is not None else CheckStatus.NOT_CHECKED,
                report=report,
                analysis_error=analysis_error,
            ),
            created=created,
        )

    async def get(self, submission_id: UUID) -> SubmissionResult:
        submission = await self.store.get(submission_id)
        analysis_error = None
        try:
            state = await self.analyze.state(submission_id)
        except UseCaseError as error:
            if error.code not in ANALYZE_OUTAGE_CODES:
                raise
            state = AnalysisState()
            analysis_error = error.code
        return SubmissionResult(
            **asdict(submission),
            status=state.status,
            report=state.report,
            analysis_error=analysis_error,
        )

    async def assignment_reports(self, assignment_id: str) -> list[AssignmentReport]:
        submissions = await self.store.for_assignment(assignment_id)
        if not submissions:
            return []
        ids = [submission.submission_id for submission in submissions]
        states = await self.analyze.states(ids)
        if states.keys() != set(ids):
            raise UseCaseError(
                ErrorCode.BAD_UPSTREAM_RESPONSE,
                "Analyze вернул неполную сводку",
                stage="analyze",
            )
        entries = []
        for submission in submissions:
            state = states[submission.submission_id]
            entries.append(
                AssignmentReport(
                    submission_id=submission.submission_id,
                    student_id=submission.student_id,
                    submitted_at=submission.submitted_at,
                    status=state.status,
                    success=state.report.success if state.report is not None else None,
                )
            )
        return entries

