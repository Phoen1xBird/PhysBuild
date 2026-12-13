from uuid import UUID

import httpx
from pydantic import TypeAdapter

from common.contracts import Registration, Submission, Upload
from common.http_client import request_json

registration_adapter = TypeAdapter(Registration)
submission_adapter = TypeAdapter(Submission)
submissions_adapter = TypeAdapter(list[Submission])


class StoreClient:
    def __init__(self, client: httpx.AsyncClient, timeout_seconds: float) -> None:
        self.client = client
        self.timeout_seconds = timeout_seconds

    async def register(self, key: str, upload: Upload) -> Registration:
        return await request_json(
            self.client,
            "store",
            self.timeout_seconds,
            "POST",
            "/internal/submissions",
            registration_adapter,
            headers={"Idempotency-Key": key},
            data={"student_id": upload.student_id, "assignment_id": upload.assignment_id},
            files={"file": (upload.filename, upload.file, upload.content_type)},
        )

    async def get(self, submission_id: UUID) -> Submission:
        return await request_json(
            self.client,
            "store",
            self.timeout_seconds,
            "GET",
            f"/internal/submissions/{submission_id}",
            submission_adapter,
        )

    async def for_assignment(self, assignment_id: str) -> list[Submission]:
        return await request_json(
            self.client,
            "store",
            self.timeout_seconds,
            "GET",
            "/internal/submissions",
            submissions_adapter,
            params={"assignment_id": assignment_id},
        )

