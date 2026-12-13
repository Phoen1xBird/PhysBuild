from datetime import UTC, datetime
from time import time
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    Engine,
    Float,
    Index,
    Integer,
    MetaData,
    RowMapping,
    String,
    Table,
    Text,
    insert,
    select,
    update,
)

from common.contracts import Registration, Submission, Upload
from common.errors import ErrorCode, UseCaseError
from common.sqlite import write_transaction
from store.core.submissions import Artifact, UploadClaim

metadata = MetaData()
submissions = Table(
    "submissions",
    metadata,
    Column("submission_id", String(36), primary_key=True),
    Column("artifact_id", String(36), unique=True, nullable=False),
    Column("object_key", String, unique=True, nullable=False),
    Column("idempotency_key", String(128), unique=True, nullable=False),
    Column("fingerprint", Text, nullable=False),
    Column("student_id", String(128), nullable=False),
    Column("assignment_id", String(128), nullable=False),
    Column("filename", String(255), nullable=False),
    Column("size_bytes", Integer, nullable=False),
    Column("submitted_at", Float),
    Column("lease_token", String(36)),
    Column("lease_expires_at", Float),
    CheckConstraint("size_bytes >= 0"),
    CheckConstraint("(lease_token IS NULL) = (lease_expires_at IS NULL)"),
    CheckConstraint("submitted_at IS NULL OR lease_token IS NULL"),
    Index("ix_submissions_assignment", "assignment_id", "submitted_at", "submission_id"),
)


def stored_submission(row: RowMapping) -> Submission:
    return Submission(
        submission_id=UUID(row["submission_id"]),
        artifact_id=UUID(row["artifact_id"]),
        student_id=row["student_id"],
        assignment_id=row["assignment_id"],
        filename=row["filename"],
        size_bytes=row["size_bytes"],
        submitted_at=datetime.fromtimestamp(row["submitted_at"], UTC),
    )


class SQLiteSubmissions:
    def __init__(self, engine: Engine, lease_seconds: float) -> None:
        self.engine = engine
        self.lease_seconds = lease_seconds

    def claim(self, key: str, fingerprint: str, upload: Upload) -> Registration | UploadClaim:
        token = str(uuid4())
        with write_transaction(self.engine) as connection:
            now = time()
            lease = {"lease_token": token, "lease_expires_at": now + self.lease_seconds}
            existing = connection.execute(
                select(submissions).where(submissions.c.idempotency_key == key)
            ).mappings().one_or_none()
            if existing is None:
                submission_id = uuid4()
                artifact_id = uuid4()
                object_key = f"artifacts/{artifact_id}"
                connection.execute(
                    insert(submissions).values(
                        submission_id=str(submission_id),
                        artifact_id=str(artifact_id),
                        object_key=object_key,
                        idempotency_key=key,
                        fingerprint=fingerprint,
                        student_id=upload.student_id,
                        assignment_id=upload.assignment_id,
                        filename=upload.filename,
                        size_bytes=upload.size_bytes,
                        **lease,
                    )
                )
                return UploadClaim(submission_id=submission_id, object_key=object_key, token=token)

            if existing["fingerprint"] != fingerprint:
                raise UseCaseError(
                    ErrorCode.IDEMPOTENCY_CONFLICT,
                    "Этот ключ идемпотентности уже связан с другой загрузкой",
                    stage="store",
                )
            if existing["submitted_at"] is not None:
                return Registration(submission=stored_submission(existing), created=False)
            if existing["lease_expires_at"] is not None and existing["lease_expires_at"] > now:
                raise UseCaseError(
                    ErrorCode.UPLOAD_IN_PROGRESS,
                    "Пакет уже сохраняется. Повторите запрос позже",
                    stage="store",
                    retryable=True,
                )

            connection.execute(
                update(submissions)
                .where(submissions.c.submission_id == existing["submission_id"])
                .values(**lease)
            )
            return UploadClaim(
                submission_id=UUID(existing["submission_id"]),
                object_key=existing["object_key"],
                token=token,
            )

    def finish(self, claim: UploadClaim) -> Registration:
        with write_transaction(self.engine) as connection:
            now = time()
            row = connection.execute(
                update(submissions)
                .where(
                    submissions.c.submission_id == str(claim.submission_id),
                    submissions.c.lease_token == claim.token,
                    submissions.c.lease_expires_at > now,
                )
                .values(submitted_at=now, lease_token=None, lease_expires_at=None)
                .returning(submissions)
            ).mappings().one_or_none()
            if row is not None:
                return Registration(submission=stored_submission(row), created=True)

            existing = connection.execute(
                select(submissions).where(
                    submissions.c.submission_id == str(claim.submission_id),
                    submissions.c.submitted_at.is_not(None),
                )
            ).mappings().one_or_none()
            if existing is not None:
                return Registration(submission=stored_submission(existing), created=False)
            raise UseCaseError(
                ErrorCode.UPLOAD_IN_PROGRESS,
                "Срок попытки записи истёк. Повторите загрузку с тем же ключом",
                stage="store",
                retryable=True,
            )

    def release(self, claim: UploadClaim) -> None:
        with write_transaction(self.engine) as connection:
            connection.execute(
                update(submissions)
                .where(
                    submissions.c.submission_id == str(claim.submission_id),
                    submissions.c.lease_token == claim.token,
                )
                .values(lease_token=None, lease_expires_at=None)
            )

    def get(self, submission_id: UUID) -> Submission:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(submissions).where(
                    submissions.c.submission_id == str(submission_id),
                    submissions.c.submitted_at.is_not(None),
                )
            ).mappings().one_or_none()
        if row is None:
            raise UseCaseError(ErrorCode.SUBMISSION_NOT_FOUND, "Сдача не найдена", stage="store")
        return stored_submission(row)

    def for_assignment(self, assignment_id: str) -> list[Submission]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(submissions)
                .where(
                    submissions.c.assignment_id == assignment_id,
                    submissions.c.submitted_at.is_not(None),
                )
                .order_by(submissions.c.submitted_at, submissions.c.submission_id)
            ).mappings()
            return [stored_submission(row) for row in rows]

    def artifact(self, artifact_id: UUID) -> Artifact:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(submissions.c.object_key, submissions.c.filename, submissions.c.size_bytes)
                .where(
                    submissions.c.artifact_id == str(artifact_id),
                    submissions.c.submitted_at.is_not(None),
                )
            ).mappings().one_or_none()
        if row is None:
            raise UseCaseError(ErrorCode.ARTIFACT_NOT_FOUND, "Артефакт не найден", stage="store")
        return Artifact(
            object_key=row["object_key"], filename=row["filename"], size_bytes=row["size_bytes"]
        )

