from uuid import UUID

from fastapi import APIRouter

from analyze.apps.dependencies import AnalyzeService
from common.contracts import AnalysisState
from common.web import error_responses

get_report_router = APIRouter()


@get_report_router.get("/{submission_id}", name="state", responses=error_responses(503))
def get_report_app(submission_id: UUID, service: AnalyzeService) -> AnalysisState:
    return service.states([submission_id])[submission_id]
