from uuid import UUID

from fastapi import APIRouter, Response

from common.contracts import SubmissionResult
from common.web import error_responses
from gateway.apps.dependencies import AcceptHeader, SubmissionsService
from gateway.templates.responses import EVENT_STREAM_CONTENT, submission_response

post_analysis_router = APIRouter()


@post_analysis_router.post(
    "/{submission_id}/analysis",
    name="retry",
    summary="Повторить проверку сохранённой сдачи",
    response_model=SubmissionResult,
    responses={
        200: {"content": EVENT_STREAM_CONTENT},
        **error_responses(404, 409, 502, 503, 504),
    },
)
async def post_analysis_app(
    submission_id: UUID,
    service: SubmissionsService,
    accept: AcceptHeader = "application/json",
) -> Response:
    return await submission_response(service.retry(submission_id), accept, start_stage="analyze")
