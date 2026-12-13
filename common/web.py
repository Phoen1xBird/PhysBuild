from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, Form, Header, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import StringConstraints

from common.contracts import Upload
from common.errors import ErrorBody, ErrorCode, UseCaseError

STATUS_BY_CODE = {
    ErrorCode.INVALID_REQUEST: 422,
    ErrorCode.FILE_TOO_LARGE: 413,
    ErrorCode.SUBMISSION_NOT_FOUND: 404,
    ErrorCode.ARTIFACT_NOT_FOUND: 404,
    ErrorCode.IDEMPOTENCY_CONFLICT: 409,
    ErrorCode.UPLOAD_IN_PROGRESS: 409,
    ErrorCode.ANALYSIS_IN_PROGRESS: 409,
    ErrorCode.ANALYSIS_CONFLICT: 409,
    ErrorCode.STORAGE_UNAVAILABLE: 503,
    ErrorCode.STORAGE_TIMEOUT: 504,
    ErrorCode.STORE_UNAVAILABLE: 503,
    ErrorCode.STORE_TIMEOUT: 504,
    ErrorCode.ANALYZE_UNAVAILABLE: 503,
    ErrorCode.ANALYZE_TIMEOUT: 504,
    ErrorCode.DATABASE_UNAVAILABLE: 503,
    ErrorCode.BAD_UPSTREAM_RESPONSE: 502,
    ErrorCode.INTERNAL_ERROR: 500,
}

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
StudentField = Annotated[Identifier, Form()]
AssignmentField = Annotated[Identifier, Form()]
FileField = Annotated[UploadFile, File()]
IdempotencyHeader = Annotated[Identifier, Header(alias="Idempotency-Key")]


def get_upload_limit(request: Request) -> int:
    return request.app.state.max_upload_bytes


UploadLimit = Annotated[int, Depends(get_upload_limit)]


def upload_from_form(
    file: UploadFile, student_id: str, assignment_id: str, max_upload_bytes: int
) -> Upload:
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not filename or len(filename) > 255 or file.size is None:
        raise UseCaseError(ErrorCode.INVALID_REQUEST, "Укажите корректное имя файла")
    if file.size > max_upload_bytes:
        raise UseCaseError(
            ErrorCode.FILE_TOO_LARGE, f"Размер файла превышает {max_upload_bytes} байт"
        )
    return Upload(
        student_id=student_id,
        assignment_id=assignment_id,
        filename=filename,
        content_type="application/octet-stream",
        size_bytes=file.size,
        file=file.file,
    )


def error_response(error: UseCaseError) -> JSONResponse:
    return JSONResponse(
        status_code=STATUS_BY_CODE[error.code],
        content=jsonable_encoder(error.body(), exclude_none=True),
    )


def error_responses(*statuses: int) -> dict[int, dict[str, Any]]:
    return {status: {"model": ErrorBody} for status in statuses}


def create_api(
    title: str,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]],
) -> FastAPI:
    app = FastAPI(title=title, version="0.1.0", lifespan=lifespan)

    @app.get("/health", tags=["Состояние"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(UseCaseError)
    async def on_use_case_error(_request: Request, error: UseCaseError) -> JSONResponse:
        return error_response(error)

    @app.exception_handler(RequestValidationError)
    async def on_validation_error(_request: Request, error: RequestValidationError) -> JSONResponse:
        fields = ", ".join(sorted({".".join(map(str, item["loc"])) for item in error.errors()}))
        return error_response(UseCaseError(ErrorCode.INVALID_REQUEST, f"Проверьте поля: {fields}"))

    return app

