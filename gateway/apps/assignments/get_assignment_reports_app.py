from fastapi import APIRouter

from common.contracts import AssignmentReport
from common.web import error_responses
from gateway.apps.dependencies import SubmissionsService

get_assignment_reports_router = APIRouter()


@get_assignment_reports_router.get(
    "/{assignment_id}/reports",
    name="assignment_reports",
    summary="Получить сводку по заданию",
    responses=error_responses(502, 503, 504),
)
async def get_assignment_reports_app(
    assignment_id: str, service: SubmissionsService
) -> list[AssignmentReport]:
    return await service.assignment_reports(assignment_id)
