"""Centralized structured logging configuration using Python stdlib logging."""
import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings

REQUEST_ID_CTX: ContextVar[str | None] = ContextVar("request_id", default=None)

_HANDLER_MARKER = "_atlas_structured_handler"
_ALLOWED_EXTRA_FIELDS = ("method", "path", "status_code", "duration_ms")


def get_request_id() -> str:
    """Return the active request ID for the current context, or '-' outside a request."""
    return REQUEST_ID_CTX.get() or "-"


class RequestIDFilter(logging.Filter):
    """Attach the active request ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


class JsonLogFormatter(logging.Formatter):
    """Render log records as single-line JSON without dumping sensitive request data."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", get_request_id()),
            "message": record.getMessage(),
        }

        for field in _ALLOWED_EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value

        if record.exc_info:
            payload["exception_type"] = (
                record.exc_info[0].__name__ if record.exc_info[0] is not None else "Exception"
            )
            # Server-side logs always retain full traceback information for incident response;
            # client-facing HTTP responses never expose exception details or tracebacks.
            payload["traceback"] = self.formatException(record.exc_info)

        return json.dumps(payload, ensure_ascii=True)


def configure_logging(level: str | None = None) -> None:
    """Configure the root logger idempotently with structured JSON output."""
    target_level = (level or settings.LOG_LEVEL).strip().upper()
    root_logger = logging.getLogger()
    root_logger.setLevel(target_level)

    for handler in root_logger.handlers:
        if getattr(handler, _HANDLER_MARKER, False):
            handler.setLevel(target_level)
            return

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(target_level)
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(RequestIDFilter())
    setattr(handler, _HANDLER_MARKER, True)
    root_logger.addHandler(handler)
