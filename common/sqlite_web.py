import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from common.errors import ErrorCode, UseCaseError
from common.web import error_response

logger = logging.getLogger(__name__)


def register_sqlite_error_handler(app: FastAPI, *, stage: str) -> None:
    @app.exception_handler(OperationalError)
    async def on_database_error(_request: Request, error: OperationalError) -> JSONResponse:
        logger.error("SQLite operation failed in %s: %s", stage, error.orig)
        return error_response(
            UseCaseError(
                ErrorCode.DATABASE_UNAVAILABLE,
                "База данных сервиса временно недоступна",
                stage=stage,
                retryable=True,
            )
        )
