from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256 as hash_sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI

from analyze.apps.api_app import register_api_routes as register_analyze
from analyze.core.inspection import InspectionRule, inspect
from analyze.core.reports import AnalyzeSubmissions, DownloadedArtifact
from analyze.services.sqlite_reports import SQLiteReports
from analyze.services.sqlite_reports import metadata as reports_schema
from common.contracts import Upload
from common.sqlite import initialize_database, sqlite_engine
from common.sqlite_web import register_sqlite_error_handler
from common.web import create_api
from gateway.apps.api_app import register_api_routes as register_gateway
from gateway.core.submissions import Submissions
from gateway.services.analyze_client import AnalyzeClient
from gateway.services.store_client import StoreClient
from store.apps.api_app import register_api_routes as register_store
from store.core.submissions import StoreSubmissions
from store.services.sqlite_submissions import SQLiteSubmissions
from store.services.sqlite_submissions import metadata as submissions_schema

MAX_UPLOAD_BYTES = 1024 * 1024


class MemoryArtifacts:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, upload: Upload, *, sha256: str) -> None:
        contents = upload.file.read()
        assert len(contents) == upload.size_bytes
        assert hash_sha256(contents).hexdigest() == sha256
        assert self.objects.setdefault(key, contents) == contents

    def open(self, key: str) -> BytesIO:
        return BytesIO(self.objects[key])


class LocalArtifactReader:
    def __init__(self, store: StoreSubmissions) -> None:
        self.store = store

    @contextmanager
    def download(self, artifact_id: UUID, _deadline: float) -> Iterator[DownloadedArtifact]:
        artifact, body = self.store.open_artifact(artifact_id)
        with closing(body), BytesIO(body.read(artifact.size_bytes)) as file:
            yield DownloadedArtifact(artifact.filename, file, artifact.size_bytes)


@dataclass(frozen=True)
class PhysBuildSystem:
    client: httpx.AsyncClient
    storage: MemoryArtifacts
    submissions: SQLiteSubmissions
    store_transport: httpx.ASGITransport
    analyze_transport: httpx.ASGITransport


@asynccontextmanager
async def initialized(_app: FastAPI):
    yield


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def reports(tmp_path: Path) -> Iterator[SQLiteReports]:
    engine = sqlite_engine(tmp_path / "analyze.db")
    try:
        initialize_database(engine, reports_schema)
        yield SQLiteReports(engine, lease_seconds=40)
    finally:
        engine.dispose()


@pytest.fixture
def inspection_rule() -> InspectionRule:
    return inspect


@pytest.fixture
async def system(
    tmp_path: Path, reports: SQLiteReports, inspection_rule: InspectionRule
) -> AsyncIterator[PhysBuildSystem]:
    store_engine = sqlite_engine(tmp_path / "store.db")
    try:
        initialize_database(store_engine, submissions_schema)
        submissions = SQLiteSubmissions(store_engine, lease_seconds=120)
        storage = MemoryArtifacts()
        store = StoreSubmissions(submissions, storage)
        analyze = AnalyzeSubmissions(
            reports, LocalArtifactReader(store), timeout_seconds=35, inspection_rule=inspection_rule
        )

        store_app = create_api("Test Store", initialized)
        analyze_app = create_api("Test Analyze", initialized)
        store_app.state.submissions = store
        store_app.state.max_upload_bytes = MAX_UPLOAD_BYTES
        analyze_app.state.analysis = analyze
        register_sqlite_error_handler(store_app, stage="store")
        register_sqlite_error_handler(analyze_app, stage="analyze")
        register_store(store_app)
        register_analyze(analyze_app)

        store_transport = httpx.ASGITransport(app=store_app)
        analyze_transport = httpx.ASGITransport(app=analyze_app)
        store_http = httpx.AsyncClient(
            transport=store_transport, base_url="http://store"
        )
        analyze_http = httpx.AsyncClient(transport=analyze_transport, base_url="http://analyze")

        gateway_app = create_api("Test Gateway", initialized)
        gateway_app.state.submissions = Submissions(
            StoreClient(store_http, 10), AnalyzeClient(analyze_http, 10)
        )
        gateway_app.state.max_upload_bytes = MAX_UPLOAD_BYTES
        register_gateway(gateway_app)

        gateway_http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=gateway_app), base_url="http://gateway"
        )
        async with store_http, analyze_http, gateway_http:
            yield PhysBuildSystem(
                client=gateway_http,
                storage=storage,
                submissions=submissions,
                store_transport=store_transport,
                analyze_transport=analyze_transport,
            )
    finally:
        store_engine.dispose()

