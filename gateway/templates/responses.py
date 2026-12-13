import logging
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter
from sse_starlette import EventSourceResponse, JSONServerSentEvent

from common.contracts import SubmissionResult
from common.errors import ErrorCode, UseCaseError
from gateway.core.submissions import Checking, Completed, Flow, Stored

logger = logging.getLogger(__name__)
EVENT_STREAM_CONTENT = {"text/event-stream": {"schema": {"type": "string"}}}
submission_adapter = TypeAdapter(SubmissionResult)


def wants_events(accept: str) -> bool:
    qualities = {}
    for item in accept.split(","):
        media_type, *parameters = item.lower().split(";")
        quality_values = (part[2:] for part in map(str.strip, parameters) if part.startswith("q="))
        try:
            quality = float(next(quality_values, "1"))
        except ValueError:
            continue
        if 0 <= quality <= 1:
            qualities[media_type.strip()] = quality
    events = qualities.get("text/event-stream", 0)
    json = qualities.get("application/json", qualities.get("application/*", qualities.get("*/*", 0)))
    return events > 0 and events >= json


async def submission_events(flow: Flow, start_stage: str) -> AsyncIterator[JSONServerSentEvent]:
    async with aclosing(flow):
        message = "Запрос на проверку принят"
        if start_stage == "store":
            message = "Запрос принят. Сохраняем пакет"
        yield JSONServerSentEvent({"stage": start_stage, "message": message}, event="accepted")
        submission_id = None
        try:
            async for event in flow:
                match event:
                    case Stored():
                        submission_id = event.submission_id
                        yield JSONServerSentEvent(jsonable_encoder(event), event="stored")
                    case Checking():
                        yield JSONServerSentEvent(jsonable_encoder(event), event="checking")
                    case Completed():
                        yield JSONServerSentEvent(
                            submission_adapter.dump_python(
                                event.result, mode="json", exclude_defaults=True
                            ),
                            event="completed",
                        )
        except UseCaseError as error:
            yield JSONServerSentEvent(
                jsonable_encoder(error.body(), exclude_none=True), event="operation_error"
            )
        except Exception:
            logger.exception("Submission stream failed for %s", submission_id)
            error = UseCaseError(
                ErrorCode.INTERNAL_ERROR,
                "Внутренняя ошибка при обработке сдачи",
                submission_id=submission_id,
            )
            yield JSONServerSentEvent(
                jsonable_encoder(error.body(), exclude_none=True), event="operation_error"
            )


async def submission_response(
    flow: Flow, accept: str, *, start_stage: str
) -> EventSourceResponse | JSONResponse:
    headers = {"Vary": "Accept"}
    if wants_events(accept):
        return EventSourceResponse(submission_events(flow, start_stage), headers=headers, ping=15)
    async with aclosing(flow):
        async for event in flow:
            if isinstance(event, Completed):
                if event.created:
                    headers["Location"] = f"/submissions/{event.result.submission_id}"
                return JSONResponse(
                    submission_adapter.dump_python(event.result, mode="json", exclude_defaults=True),
                    status_code=201 if event.created else 200,
                    headers=headers,
                )
    raise UseCaseError(ErrorCode.INTERNAL_ERROR, "Обработка сдачи завершилась без результата")

