from fastapi import FastAPI

from analyze.apps.reports._reports_router import reports_router


def register_api_routes(app: FastAPI) -> None:
    app.include_router(reports_router, prefix="/internal", tags=["Analyze"])
