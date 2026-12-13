from fastapi import APIRouter, Response

from common.contracts import SubmissionResult
from common.web import (
    AssignmentField,
    FileField,
    IdempotencyHeader,
    StudentField,
    UploadLimit,
    error_responses,
    upload_from_form,
)
from gateway.apps.dependencies import AcceptHeader, SubmissionsService
from gateway.templates.responses import EVENT_STREAM_CONTENT, submission_response

post_submission_router = APIRouter()


@post_submission_router.post(
    "",
    name="submit",
    summary="Сдать работу и получить отчёт",
    description=(
        "Передайте Idempotency-Key и multipart-форму. "
        "Accept: text/event-stream включает поток событий accepted, stored, checking "
        "и completed или operation_error. При недоступности Analyze или таймауте "
        "сохранённая сдача возвращается со статусом not_checked и полем analysis_error."
    ),
    status_code=201,
    response_model=SubmissionResult,
    responses={
        200: {"model": SubmissionResult, "content": EVENT_STREAM_CONTENT},
        **error_responses(409, 413, 422, 502, 503, 504),
    },
)
async def post_submission_app(
    key: IdempotencyHeader,
    student_id: StudentField,
    assignment_id: AssignmentField,
    file: FileField,
    service: SubmissionsService,
    max_upload_bytes: UploadLimit,
    accept: AcceptHeader = "application/json",
) -> Response:
    upload = upload_from_form(file, student_id, assignment_id, max_upload_bytes)
    return await submission_response(service.submit(key, upload), accept, start_stage="store")
