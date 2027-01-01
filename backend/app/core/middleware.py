"""Request-ID correlation and safe access-logging middleware."""
import logging
import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import REQUEST_ID_CTX

REQUEST_ID_HEADER = "X-Request-ID"
# Use \A and \Z so trailing newlines (e.g. "abc\n") are strictly rejected.
_SAFE_REQUEST_ID_RE = re.compile(r"\A[A-Za-z0-9._-]{1,64}\Z")

logger = logging.getLogger("atlas.access")


def resolve_request_id(raw_value: str | None) -> str:
    """Accept a valid, safe incoming X-Request-ID or generate a fresh UUID4."""
    if raw_value is not None and _SAFE_REQUEST_ID_RE.match(raw_value):
        return raw_value
    return str(uuid.uuid4())


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Assign a validated request ID, bind logging context, and emit safe access logs."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        token = REQUEST_ID_CTX.set(request_id)
        request.state.request_id = request_id
        start = time.perf_counter()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers[REQUEST_ID_HEADER] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            # Log path only — never query strings, headers, cookies, or request bodies.
            logger.info(
                "http_request",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            REQUEST_ID_CTX.reset(token)
