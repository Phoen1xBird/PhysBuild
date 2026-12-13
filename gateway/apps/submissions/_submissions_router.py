from fastapi import APIRouter

from gateway.apps.submissions.get_submission_app import get_submission_router
from gateway.apps.submissions.post_analysis_app import post_analysis_router
from gateway.apps.submissions.post_submission_app import post_submission_router

submissions_router = APIRouter()
submissions_router.include_router(post_submission_router, prefix="/submissions")
submissions_router.include_router(post_analysis_router, prefix="/submissions")
submissions_router.include_router(get_submission_router, prefix="/submissions")
