from fastapi import APIRouter, Response

from common.contracts import Registration
from common.web import (
    AssignmentField,
    FileField,
    IdempotencyHeader,
    StudentField,
    UploadLimit,
    error_responses,
    upload_from_form,
)
from store.apps.dependencies import StoreService

post_submission_router = APIRouter()


@post_submission_router.post(
    "",
    name="register",
    status_code=201,
    responses={200: {"model": Registration}, **error_responses(409, 413, 422, 503, 504)},
)
def post_submission_app(
    response: Response,
    key: IdempotencyHeader,
    student_id: StudentField,
    assignment_id: AssignmentField,
    file: FileField,
    service: StoreService,
    max_upload_bytes: UploadLimit,
) -> Registration:
    upload = upload_from_form(file, student_id, assignment_id, max_upload_bytes)
    registration = service.register(key, upload)
    if not registration.created:
        response.status_code = 200
    return registration
