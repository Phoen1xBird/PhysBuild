from fastapi import FastAPI

from store.apps.artifacts.get_artifact_app import get_artifact_router
from store.apps.submissions._submissions_router import submissions_router


def register_api_routes(app: FastAPI) -> None:
    app.include_router(submissions_router, prefix="/internal", tags=["Store"])
    app.include_router(get_artifact_router, prefix="/internal/artifacts", tags=["Store"])
