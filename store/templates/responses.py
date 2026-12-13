from collections.abc import AsyncIterator
from urllib.parse import quote

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from store.core.submissions import Artifact, ArtifactBody


async def artifact_chunks(body: ArtifactBody) -> AsyncIterator[bytes]:
    try:
        while chunk := await run_in_threadpool(body.read, 64 * 1024):
            yield chunk
    finally:
        body.close()


def artifact_response(artifact: Artifact, body: ArtifactBody) -> StreamingResponse:
    filename = quote(artifact.filename, safe="")
    return StreamingResponse(
        artifact_chunks(body),
        media_type="application/octet-stream",
        headers={
            "Content-Length": str(artifact.size_bytes),
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename}",
        },
        background=BackgroundTask(body.close),
    )
