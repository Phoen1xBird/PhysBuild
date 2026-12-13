from fastapi import APIRouter

from store.apps.submissions.get_submission_app import get_submission_router
from store.apps.submissions.get_submissions_app import get_submissions_router
from store.apps.submissions.post_submission_app import post_submission_router

submissions_router = APIRouter()
submissions_router.include_router(post_submission_router, prefix="/submissions")
submissions_router.include_router(get_submission_router, prefix="/submissions")
submissions_router.include_router(get_submissions_router, prefix="/submissions")
