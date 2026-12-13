from datetime import UTC, datetime
from itertools import batched
from time import time
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Engine,
    Float,
    MetaData,
    RowMapping,
    String,
    Table,
    Text,
    insert,
    select,
    update,
)

from analyze.core.inspection import Inspection
from analyze.core.reports import AnalysisClaim, analysis_timeout
from common.contracts import AnalysisState, BuildReport, CheckStatus
from common.errors import ErrorCode, UseCaseError
from common.sqlite import write_transaction

metadata = MetaData()
reports = Table(
    "build_reports",
    metadata,
    Column("submission_id", String(36), primary_key=True),
    Column("artifact_id", String(36), nullable=False),
    Column("success", Boolean(create_constraint=True)),
    Column("code", String),
    Column("details", Text),
    Column("checked_at", Float),
    Column("lease_token", String(36)),
    Column("lease_expires_at", Float),
    CheckConstraint("(lease_token IS NULL) = (lease_expires_at IS NULL)"),
    CheckConstraint(
        "(checked_at IS NULL AND success IS NULL AND code IS NULL AND details IS NULL) OR "
        "(checked_at IS NOT NULL AND success IS NOT NULL AND code IS NOT NULL "
        "AND details IS NOT NULL AND lease_token IS NULL)"
    ),
)


def build_report(row: RowMapping) -> BuildReport:
    return BuildReport(
        submission_id=UUID(row["submission_id"]),
        success=row["success"],
        code=row["code"],
        details=row["details"],
        checked_at=datetime.fromtimestamp(row["checked_at"], UTC),
    )


def active(row: RowMapping, now: float) -> bool:
    return row["lease_expires_at"] is not None and row["lease_expires_at"] > now


class SQLiteReports:
    def __init__(self, engine: Engine, lease_seconds: float) -> None:
        self.engine = engine
        self.lease_seconds = lease_seconds

    def claim(self, submission_id: UUID, artifact_id: UUID) -> BuildReport | AnalysisClaim:
        token = str(uuid4())
        with write_transaction(self.engine) as connection:
            now = time()
            lease = {"lease_token": token, "lease_expires_at": now + self.lease_seconds}
            predicate = reports.c.submission_id == str(submission_id)
            existing = connection.execute(select(reports).where(predicate)).mappings().one_or_none()
            if existing is None:
                connection.execute(
                    insert(reports).values(
                        submission_id=str(submission_id), artifact_id=str(artifact_id), **lease
                    )
                )
            else:
                if existing["artifact_id"] != str(artifact_id):
                    raise UseCaseError(
                        ErrorCode.ANALYSIS_CONFLICT,
                        "Сдача уже связана с другим артефактом",
                        stage="analyze",
                        submission_id=submission_id,
                    )
                if existing["checked_at"] is not None:
                    return build_report(existing)
                if active(existing, now):
                    raise UseCaseError(
                        ErrorCode.ANALYSIS_IN_PROGRESS,
                        "Эта сдача уже проверяется",
                        stage="analyze",
                        retryable=True,
                        submission_id=submission_id,
                        status=CheckStatus.CHECKING,
                    )
                connection.execute(update(reports).where(predicate).values(**lease))
            return AnalysisClaim(submission_id, token)

    def finish(self, claim: AnalysisClaim, result: Inspection) -> BuildReport:
        with write_transaction(self.engine) as connection:
            now = time()
            predicate = reports.c.submission_id == str(claim.submission_id)
            row = connection.execute(
                update(reports)
                .where(
                    predicate, reports.c.lease_token == claim.token, reports.c.lease_expires_at > now
                )
                .values(
                    success=result.success,
                    code=result.code,
                    details=result.details,
                    checked_at=now,
                    lease_token=None,
                    lease_expires_at=None,
                )
                .returning(reports)
            ).mappings().one_or_none()
            if row is not None:
                return build_report(row)
            existing = connection.execute(
                select(reports).where(predicate, reports.c.checked_at.is_not(None))
            ).mappings().one_or_none()
            if existing is not None:
                return build_report(existing)
            raise analysis_timeout()

    def release(self, claim: AnalysisClaim) -> None:
        with write_transaction(self.engine) as connection:
            connection.execute(
                update(reports)
                .where(
                    reports.c.submission_id == str(claim.submission_id),
                    reports.c.lease_token == claim.token,
                )
                .values(lease_token=None, lease_expires_at=None)
            )

    def states(self, submission_ids: list[UUID]) -> dict[UUID, AnalysisState]:
        result = dict.fromkeys(submission_ids, AnalysisState())
        if not result:
            return result
        with self.engine.connect() as connection:
            connection.exec_driver_sql("BEGIN")
            now = time()
            for ids in batched(result, 500):
                rows = connection.execute(
                    select(reports).where(reports.c.submission_id.in_([str(item) for item in ids]))
                ).mappings()
                for row in rows:
                    submission_id = UUID(row["submission_id"])
                    if row["checked_at"] is not None:
                        report = build_report(row)
                        result[submission_id] = AnalysisState(status=report.status, report=report)
                    elif active(row, now):
                        result[submission_id] = AnalysisState(status=CheckStatus.CHECKING)
        return result

