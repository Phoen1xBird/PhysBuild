from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from common.config import StoreSettings
from common.sqlite import initialize_database, sqlite_engine
from common.sqlite_web import register_sqlite_error_handler
from common.web import create_api
from store.apps.api_app import register_api_routes
from store.core.submissions import StoreSubmissions
from store.services.s3 import S3Artifacts
from store.services.sqlite_submissions import SQLiteSubmissions, metadata


def create_app(settings: StoreSettings | None = None) -> FastAPI:
    settings = settings or StoreSettings()
    engine = sqlite_engine(settings.store_db_path)
    storage = S3Artifacts(settings)
    service = StoreSubmissions(SQLiteSubmissions(engine, settings.store_lease_seconds), storage)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            initialize_database(engine, metadata)
            yield
        finally:
            storage.close()
            engine.dispose()

    app = create_api("PhysBuild Store", lifespan)
    app.state.submissions = service
    app.state.max_upload_bytes = settings.max_upload_bytes
    register_sqlite_error_handler(app, stage="store")
    register_api_routes(app)
    return app


settings = StoreSettings()
app = create_app(settings)

if __name__ == "__main__":
    uvicorn.run(app, host=settings.physbuild_api_host, port=settings.physbuild_api_port)
