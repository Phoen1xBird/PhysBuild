import hashlib
import json
import logging
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from common.contracts import Registration, Submission, Upload

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UploadClaim:
    submission_id: UUID
    object_key: str
    token: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Artifact:
    object_key: str
    filename: str
    size_bytes: int


class ArtifactBody(Protocol):
    def read(self, size: int) -> bytes: ...

    def close(self) -> None: ...


class ArtifactStorage(Protocol):
    def put(self, key: str, upload: Upload, *, sha256: str) -> None: ...

    def open(self, key: str) -> ArtifactBody: ...


class SubmissionRepository(Protocol):
    def claim(self, key: str, fingerprint: str, upload: Upload) -> Registration | UploadClaim: ...

    def finish(self, claim: UploadClaim) -> Registration: ...

    def release(self, claim: UploadClaim) -> None: ...

    def get(self, submission_id: UUID) -> Submission: ...

    def for_assignment(self, assignment_id: str) -> list[Submission]: ...

    def artifact(self, artifact_id: UUID) -> Artifact: ...


class StoreSubmissions:
    def __init__(self, repository: SubmissionRepository, storage: ArtifactStorage) -> None:
        self.repository = repository
        self.storage = storage

    def register(self, key: str, upload: Upload) -> Registration:
        digest = hashlib.sha256()
        upload.file.seek(0)
        while chunk := upload.file.read(64 * 1024):
            digest.update(chunk)
        upload.file.seek(0)
        checksum = digest.hexdigest()
        fingerprint = json.dumps(
            [upload.student_id, upload.assignment_id, upload.filename, checksum],
            ensure_ascii=False,
            separators=(",", ":"),
        )

        reservation = self.repository.claim(key, fingerprint, upload)
        if isinstance(reservation, Registration):
            return reservation

        try:
            self.storage.put(reservation.object_key, upload, sha256=checksum)
            return self.repository.finish(reservation)
        except Exception:
            try:
                self.repository.release(reservation)
            except Exception:
                logger.exception("Could not release upload claim %s", reservation.submission_id)
            raise

    def get(self, submission_id: UUID) -> Submission:
        return self.repository.get(submission_id)

    def for_assignment(self, assignment_id: str) -> list[Submission]:
        return self.repository.for_assignment(assignment_id)

    def open_artifact(self, artifact_id: UUID) -> tuple[Artifact, ArtifactBody]:
        artifact = self.repository.artifact(artifact_id)
        return artifact, self.storage.open(artifact.object_key)

