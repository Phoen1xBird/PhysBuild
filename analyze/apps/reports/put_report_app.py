from uuid import UUID

from fastapi import APIRouter

from analyze.apps.dependencies import AnalyzeService
from common.contracts import AnalysisRequest, BuildReport
from common.web import error_responses

put_report_router = APIRouter()


@put_report_router.put(
    "/{submission_id}", name="check", responses=error_responses(404, 409, 502, 503, 504)
)
def put_report_app(
    submission_id: UUID, request: AnalysisRequest, service: AnalyzeService
) -> BuildReport:
    return service.check(submission_id, request.artifact_id)
