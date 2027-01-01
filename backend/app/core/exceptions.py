"""Global exception handlers providing a consistent, sanitized error envelope."""
import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_request_id
from app.core.middleware import REQUEST_ID_HEADER

logger = logging.getLogger("atlas.errors")

_STATUS_ERROR_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "validation_error",
    429: "too_many_requests",
    500: "internal_server_error",
    503: "service_unavailable",
}


def _resolve_request_id(request: Request) -> str:
    state_id = getattr(request.state, "request_id", None)
    if isinstance(state_id, str) and state_id:
        return state_id
    return get_request_id()


def _error_response(
    request: Request,
    *,
    status_code: int,
    error: str,
    message: str,
    headers: dict[str, str] | None = None,
    errors: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    request_id = _resolve_request_id(request)
    merged_headers = dict(headers) if headers else {}
    merged_headers[REQUEST_ID_HEADER] = request_id

    body: dict[str, Any] = {
        "error": error,
        "message": message,
        # Retained alongside `message` for compatibility with standard FastAPI clients/tests.
        "detail": message,
        "request_id": request_id,
    }
    if errors is not None:
        body["errors"] = errors

    return JSONResponse(
        status_code=status_code,
        content=body,
        headers=merged_headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers for consistent, sanitized JSON errors."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        error_code = _STATUS_ERROR_CODES.get(exc.status_code, "http_error")
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return _error_response(
            request,
            status_code=exc.status_code,
            error=error_code,
            message=message,
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Expose field location, type, and message only — never echo raw input values
        # (which may contain passwords or tokens).
        sanitized_errors = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "msg": str(err.get("msg", "Invalid value")),
                "type": str(err.get("type", "value_error")),
            }
            for err in exc.errors()
        ]
        return _error_response(
            request,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error="validation_error",
            message="Request validation failed",
            errors=sanitized_errors,
        )

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        logger.exception(
            "database_error",
            extra={"method": request.method, "path": request.url.path},
        )
        return _error_response(
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error="database_error",
            message="An internal database error occurred",
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            extra={"method": request.method, "path": request.url.path},
        )
        return _error_response(
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error="internal_server_error",
            message="An unexpected internal error occurred",
        )
