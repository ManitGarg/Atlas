"""Tests for centralized logging, Request-ID middleware, and global error handlers."""
import json
import logging
import uuid

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import JsonLogFormatter, REQUEST_ID_CTX, configure_logging, get_request_id
from app.core.middleware import REQUEST_ID_HEADER, RequestIDMiddleware


class _SampleBody(BaseModel):
    password: str
    age: int


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)
    register_exception_handlers(app)

    @app.get("/ok")
    def ok():
        return {"request_id": get_request_id()}

    @app.get("/err-401")
    def err_401():
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.get("/err-429")
    def err_429():
        raise HTTPException(
            status_code=429,
            detail="Rate limited",
            headers={"Retry-After": "42"},
        )

    @app.post("/validate")
    def validate(body: _SampleBody):
        return {"ok": True}

    @app.get("/err-db")
    def err_db():
        raise OperationalError(
            "SELECT * FROM users WHERE password='supersecretvalue'",
            {"secret": "db-password-leak"},
            Exception("psycopg2 connection refused postgres://user:pass@host/db"),
        )

    @app.get("/err-unhandled")
    def err_unhandled():
        raise RuntimeError("internal secret boom token=eyJhbGciOiJIUzI1NiJ9")

    return app


def test_valid_incoming_request_id_preserved_and_context_reset(caplog) -> None:
    app = _build_test_app()
    client = TestClient(app)
    incoming_id = "req_abc-123.XYZ"

    with caplog.at_level(logging.INFO, logger="atlas.access"):
        resp = client.get("/ok", headers={REQUEST_ID_HEADER: incoming_id})

    assert resp.status_code == 200
    assert resp.headers[REQUEST_ID_HEADER] == incoming_id
    assert resp.json()["request_id"] == incoming_id
    # ContextVar reset after request completion
    assert REQUEST_ID_CTX.get() is None

    access_records = [r for r in caplog.records if r.name == "atlas.access"]
    assert len(access_records) == 1
    rec = access_records[0]
    assert rec.request_id == incoming_id
    assert rec.method == "GET"
    assert rec.path == "/ok"
    assert rec.status_code == 200
    assert isinstance(rec.duration_ms, float)


def test_missing_request_id_generates_uuid4() -> None:
    app = _build_test_app()
    client = TestClient(app)
    resp = client.get("/ok")
    assert resp.status_code == 200
    rid = resp.headers[REQUEST_ID_HEADER]
    parsed = uuid.UUID(rid)
    assert parsed.version == 4
    assert resp.json()["request_id"] == rid
    assert REQUEST_ID_CTX.get() is None


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "a" * 65,
        "bad id with spaces",
        "bad\r\ninjected",
        "bad\ntrailing",
        "bad;header=value",
        "../traversal",
    ],
)
def test_invalid_oversized_and_crlf_request_ids_replaced(bad_id: str) -> None:
    app = _build_test_app()
    # Test directly with resolve_request_id so httpx does not reject CRLF headers itself
    from app.core.middleware import resolve_request_id

    resolved = resolve_request_id(bad_id)
    assert resolved != bad_id
    assert uuid.UUID(resolved).version == 4

    # Also verify middleware replaces valid-header-syntax bad values over HTTP
    if "\r" not in bad_id and "\n" not in bad_id:
        client = TestClient(app)
        resp = client.get("/ok", headers={REQUEST_ID_HEADER: bad_id})
        assert resp.status_code == 200
        rid = resp.headers[REQUEST_ID_HEADER]
        assert rid != bad_id
        assert uuid.UUID(rid).version == 4


def test_http_exceptions_preserve_headers_and_envelope() -> None:
    app = _build_test_app()
    client = TestClient(app)

    r401 = client.get("/err-401")
    assert r401.status_code == 401
    assert r401.headers["www-authenticate"] == "Bearer"
    body401 = r401.json()
    assert body401["error"] == "unauthorized"
    assert body401["message"] == "Invalid credentials"
    assert body401["request_id"] == r401.headers[REQUEST_ID_HEADER]

    r429 = client.get("/err-429")
    assert r429.status_code == 429
    assert r429.headers["retry-after"] == "42"
    body429 = r429.json()
    assert body429["error"] == "too_many_requests"
    assert body429["message"] == "Rate limited"
    assert body429["request_id"] == r429.headers[REQUEST_ID_HEADER]

    r404 = client.get("/does-not-exist")
    assert r404.status_code == 404
    body404 = r404.json()
    assert body404["error"] == "not_found"
    assert body404["request_id"] == r404.headers[REQUEST_ID_HEADER]


def test_validation_error_envelope_does_not_echo_sensitive_input() -> None:
    app = _build_test_app()
    client = TestClient(app)
    secret_pw = "my-ultra-secret-password-value"
    resp = client.post("/validate", json={"password": secret_pw, "age": "not-an-int"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"] == "validation_error"
    assert body["message"] == "Request validation failed"
    assert body["request_id"] == resp.headers[REQUEST_ID_HEADER]
    assert secret_pw not in resp.text
    assert len(body["errors"]) == 1
    assert "input" not in body["errors"][0]


def test_db_and_unhandled_exceptions_return_sanitized_500() -> None:
    app = _build_test_app()
    client = TestClient(app, raise_server_exceptions=False)

    rdb = client.get("/err-db")
    assert rdb.status_code == 500
    body_db = rdb.json()
    assert body_db["error"] == "database_error"
    assert body_db["message"] == "An internal database error occurred"
    assert body_db["request_id"] == rdb.headers[REQUEST_ID_HEADER]
    for leaked in ("supersecretvalue", "db-password-leak", "postgres://", "SELECT", "Traceback"):
        assert leaked not in rdb.text

    runh = client.get("/err-unhandled")
    assert runh.status_code == 500
    body_unh = runh.json()
    assert body_unh["error"] == "internal_server_error"
    assert body_unh["message"] == "An unexpected internal error occurred"
    assert body_unh["request_id"] == runh.headers[REQUEST_ID_HEADER]
    for leaked in ("internal secret boom", "eyJhbGciOiJIUzI1NiJ9", "Traceback"):
        assert leaked not in runh.text


def test_access_log_never_logs_query_strings_or_authorization_headers(caplog) -> None:
    app = _build_test_app()
    client = TestClient(app)
    secret_token = "eyJhbGciOiJIUzI1NiJ9.supersecret"

    with caplog.at_level(logging.INFO, logger="atlas.access"):
        resp = client.get(
            "/ok?token=query-secret-value",
            headers={"Authorization": f"Bearer {secret_token}", "Cookie": "session=secretcookie"},
        )

    assert resp.status_code == 200
    formatter = JsonLogFormatter()
    formatted = "\n".join(
        formatter.format(r) for r in caplog.records if r.name == "atlas.access"
    )
    parsed = json.loads(formatted)
    assert parsed["path"] == "/ok"
    assert parsed["request_id"] == resp.headers[REQUEST_ID_HEADER]
    for secret in ("query-secret-value", secret_token, "secretcookie", "Authorization"):
        assert secret not in formatted


def test_configure_logging_is_idempotent() -> None:
    root = logging.getLogger()
    configure_logging("INFO")
    count_after_first = sum(
        1 for h in root.handlers if getattr(h, "_atlas_structured_handler", False)
    )
    configure_logging("DEBUG")
    count_after_second = sum(
        1 for h in root.handlers if getattr(h, "_atlas_structured_handler", False)
    )
    assert count_after_first == 1
    assert count_after_second == 1
    assert root.level == logging.DEBUG
    configure_logging("INFO")


def test_settings_validates_and_normalizes_log_level() -> None:
    s = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg2://u:p@localhost/db",
        SECRET_KEY="a" * 32,
        LOG_LEVEL="  debug ",
    )
    assert s.LOG_LEVEL == "DEBUG"

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            DATABASE_URL="postgresql+psycopg2://u:p@localhost/db",
            SECRET_KEY="a" * 32,
            LOG_LEVEL="VERBOSE",
        )
