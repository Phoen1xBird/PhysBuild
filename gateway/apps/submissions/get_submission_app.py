from uuid import UUID

from fastapi import APIRouter

from common.contracts import SubmissionResult
from common.web import error_responses
from gateway.apps.dependencies import SubmissionsService

get_submission_router = APIRouter()


@get_submission_router.get(
    "/{submission_id}",
    name="get",
    summary="Получить сдачу и состояние проверки",
    description=(
        "При недоступности Analyze или таймауте возвращает сохранённую сдачу "
        "со статусом not_checked и полем analysis_error."
    ),
    response_model_exclude_defaults=True,
    responses=error_responses(404, 502, 503, 504),
)
async def get_submission_app(submission_id: UUID, service: SubmissionsService) -> SubmissionResult:
    return await service.get(submission_id)
