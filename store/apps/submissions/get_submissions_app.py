from fastapi import APIRouter

from common.contracts import Submission
from common.web import error_responses
from store.apps.dependencies import StoreService

get_submissions_router = APIRouter()


@get_submissions_router.get("", name="list_submissions", responses=error_responses(503))
def get_submissions_app(assignment_id: str, service: StoreService) -> list[Submission]:
    return service.for_assignment(assignment_id)
