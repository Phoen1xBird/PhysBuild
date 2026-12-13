from fastapi import FastAPI

from gateway.apps.assignments.get_assignment_reports_app import get_assignment_reports_router
from gateway.apps.submissions._submissions_router import submissions_router


def register_api_routes(app: FastAPI) -> None:
    app.include_router(submissions_router, tags=["Сдачи"])
    app.include_router(get_assignment_reports_router, prefix="/assignments", tags=["Задания"])
