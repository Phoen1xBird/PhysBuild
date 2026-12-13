import asyncio
from typing import Any, Literal, TypeVar

import httpx
from pydantic import TypeAdapter, ValidationError

from common.errors import ErrorBody, ErrorCode, UseCaseError

Upstream = Literal["store", "analyze"]
T = TypeVar("T")
error_adapter = TypeAdapter(ErrorBody)


def dependency_error(service: Upstream, *, timed_out: bool) -> UseCaseError:
    code = {
        ("store", True): ErrorCode.STORE_TIMEOUT,
        ("store", False): ErrorCode.STORE_UNAVAILABLE,
        ("analyze", True): ErrorCode.ANALYZE_TIMEOUT,
        ("analyze", False): ErrorCode.ANALYZE_UNAVAILABLE,
    }[(service, timed_out)]
    label = "Store" if service == "store" else "Analyze"
    message = f"Истёк срок ожидания {label}" if timed_out else f"Сервис {label} недоступен"
    return UseCaseError(code, message, stage=service, retryable=True)


def ensure_success(response: httpx.Response, service: Upstream) -> None:
    if response.is_success:
        return
    try:
        error = error_adapter.validate_json(response.content)
    except ValidationError:
        if response.status_code in {503, 504}:
            raise dependency_error(service, timed_out=response.status_code == 504) from None
        raise UseCaseError(
            ErrorCode.BAD_UPSTREAM_RESPONSE, "Внутренний сервис вернул ошибку", stage=service
        ) from None
    raise UseCaseError(
        error.code,
        error.message,
        stage=error.stage or service,
        retryable=error.retryable,
        submission_id=error.submission_id,
        status=error.status,
    )


async def request_json(
    client: httpx.AsyncClient,
    service: Upstream,
    deadline_seconds: float,
    method: str,
    path: str,
    adapter: TypeAdapter[T],
    **kwargs: Any,
) -> T:
    try:
        async with asyncio.timeout(deadline_seconds):
            response = await client.request(method, path, **kwargs)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise dependency_error(service, timed_out=True) from exc
    except httpx.RequestError as exc:
        raise dependency_error(service, timed_out=False) from exc
    ensure_success(response, service)
    try:
        return adapter.validate_json(response.content)
    except ValidationError as exc:
        raise UseCaseError(
            ErrorCode.BAD_UPSTREAM_RESPONSE, "Внутренний сервис вернул неверный формат", stage=service
        ) from exc

