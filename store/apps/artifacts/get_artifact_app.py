from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from common.web import error_responses
from store.apps.dependencies import StoreService
from store.templates.responses import artifact_response

get_artifact_router = APIRouter()


@get_artifact_router.get(
    "/{artifact_id}",
    name="get_artifact",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
            }
        },
        **error_responses(404, 503, 504),
    },
)
def get_artifact_app(artifact_id: UUID, service: StoreService) -> StreamingResponse:
    artifact, body = service.open_artifact(artifact_id)
    return artifact_response(artifact, body)
