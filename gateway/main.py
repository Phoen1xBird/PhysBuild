from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI

from common.config import GatewaySettings
from common.web import create_api
from gateway.apps.api_app import register_api_routes
from gateway.core.submissions import Submissions
from gateway.services.analyze_client import AnalyzeClient
from gateway.services.store_client import StoreClient


def create_app(settings: GatewaySettings | None = None) -> FastAPI:
    settings = settings or GatewaySettings()
    store = httpx.AsyncClient(
        base_url=settings.store_url,
        trust_env=False,
        timeout=httpx.Timeout(settings.store_timeout_seconds, connect=3),
    )
    analyze = httpx.AsyncClient(
        base_url=settings.analyze_url,
        trust_env=False,
        timeout=httpx.Timeout(settings.analyze_http_timeout_seconds, connect=3),
    )
    service = Submissions(
        StoreClient(store, settings.store_timeout_seconds),
        AnalyzeClient(analyze, settings.analyze_http_timeout_seconds),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async with store, analyze:
            yield

    app = create_api("PhysBuild Gateway", lifespan)
    app.state.submissions = service
    app.state.max_upload_bytes = settings.max_upload_bytes
    register_api_routes(app)
    return app


settings = GatewaySettings()
app = create_app(settings)

if __name__ == "__main__":
    uvicorn.run(app, host=settings.physbuild_api_host, port=settings.physbuild_api_port)
