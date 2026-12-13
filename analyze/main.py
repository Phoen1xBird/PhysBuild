from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI

from analyze.apps.api_app import register_api_routes
from analyze.core.inspection import inspect
from analyze.core.reports import AnalyzeSubmissions
from analyze.services.http_artifacts import StoreArtifacts
from analyze.services.sqlite_reports import SQLiteReports, metadata
from common.config import AnalyzeSettings
from common.sqlite import initialize_database, sqlite_engine
from common.sqlite_web import register_sqlite_error_handler
from common.web import create_api


def create_app(settings: AnalyzeSettings | None = None) -> FastAPI:
    settings = settings or AnalyzeSettings()
    engine = sqlite_engine(settings.analyze_db_path)
    client = httpx.Client(base_url=settings.store_url, trust_env=False)
    service = AnalyzeSubmissions(
        SQLiteReports(engine, lease_seconds=settings.analysis_timeout_seconds + 5),
        StoreArtifacts(client, settings.max_upload_bytes),
        timeout_seconds=settings.analysis_timeout_seconds,
        inspection_rule=inspect,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            initialize_database(engine, metadata)
            yield
        finally:
            client.close()
            engine.dispose()

    app = create_api("PhysBuild Analyze", lifespan)
    app.state.analysis = service
    register_sqlite_error_handler(app, stage="analyze")
    register_api_routes(app)
    return app


settings = AnalyzeSettings()
app = create_app(settings)

if __name__ == "__main__":
    uvicorn.run(app, host=settings.physbuild_api_host, port=settings.physbuild_api_port)
