from uuid import UUID

import httpx
from pydantic import TypeAdapter

from common.contracts import AnalysisState, BuildReport
from common.http_client import request_json

report_adapter = TypeAdapter(BuildReport)
state_adapter = TypeAdapter(AnalysisState)
states_adapter = TypeAdapter(dict[UUID, AnalysisState])


class AnalyzeClient:
    def __init__(self, client: httpx.AsyncClient, timeout_seconds: float) -> None:
        self.client = client
        self.timeout_seconds = timeout_seconds

    async def check(self, submission_id: UUID, artifact_id: UUID) -> BuildReport:
        return await request_json(
            self.client,
            "analyze",
            self.timeout_seconds,
            "PUT",
            f"/internal/reports/{submission_id}",
            report_adapter,
            json={"artifact_id": str(artifact_id)},
        )

    async def state(self, submission_id: UUID) -> AnalysisState:
        return await request_json(
            self.client,
            "analyze",
            self.timeout_seconds,
            "GET",
            f"/internal/reports/{submission_id}",
            state_adapter,
        )

    async def states(self, submission_ids: list[UUID]) -> dict[UUID, AnalysisState]:
        return await request_json(
            self.client,
            "analyze",
            self.timeout_seconds,
            "POST",
            "/internal/reports/query",
            states_adapter,
            json={"submission_ids": [str(item) for item in submission_ids]},
        )
