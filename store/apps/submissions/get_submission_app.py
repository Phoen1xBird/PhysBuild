from uuid import UUID

from fastapi import APIRouter

from common.contracts import Submission
from common.web import error_responses
from store.apps.dependencies import StoreService

get_submission_router = APIRouter()


@get_submission_router.get(
    "/{submission_id}", name="get_submission", responses=error_responses(404, 503)
)
def get_submission_app(submission_id: UUID, service: StoreService) -> Submission:
    return service.get(submission_id)
