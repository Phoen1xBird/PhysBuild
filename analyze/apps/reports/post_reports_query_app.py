from uuid import UUID

from fastapi import APIRouter

from analyze.apps.dependencies import AnalyzeService
from common.contracts import AnalysisQuery, AnalysisState
from common.web import error_responses

post_reports_query_router = APIRouter()


@post_reports_query_router.post("/query", name="batch_states", responses=error_responses(503))
def post_reports_query_app(
    request: AnalysisQuery, service: AnalyzeService
) -> dict[UUID, AnalysisState]:
    return service.states(request.submission_ids)
