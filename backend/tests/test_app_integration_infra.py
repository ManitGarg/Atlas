"""End-to-end integration tests verifying Stage 4.2 wiring on `app.main:app`.

Never connects to `atlas_db`. Uses a disposable PostgreSQL database for routes
that touch persistence and mocks failures for 500 handler verification.
"""
import json
import logging
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.logging import JsonLogFormatter, REQUEST_ID_CTX
from app.core.middleware import REQUEST_ID_HEADER
from app.core.rate_limit import rate_limiter
from app.db.dependencies import get_db
from app.main import app
from app.services import auth_service

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _admin_url() -> URL:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    url = make_url(override) if override else make_url(settings.DATABASE_URL)
    return url.set(database="postgres")


def _app_db_name() -> str | None:
    if os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip():
        return None
    return make_url(settings.DATABASE_URL).database


@pytest.fixture(scope="module")
def app_client():
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_infra_int_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_infra_int_")
    assert db_name != "atlas_db" and db_name != app_db

    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{db_name}"'))
    admin_engine.dispose()

    db_url = admin.set(database=db_name).render_as_string(hide_password=False)
    env = os.environ.copy()
    env["ALEMBIC_DATABASE_URL"] = db_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    engine = create_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
        cleanup_engine = create_engine(admin, isolation_level="AUTOCOMMIT")
        with cleanup_engine.connect() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :db AND pid <> pg_backend_pid()"
                ),
                {"db": db_name},
            )
            conn.execute(text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        cleanup_engine.dispose()


@pytest.fixture(autouse=True)
def _reset_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def test_real_app_request_id_401_429_422_and_context_cleanup(app_client: TestClient) -> None:
    # 1. Invalid incoming X-Request-ID replaced on real 401
    r401 = app_client.get(
        "/api/v1/users/me",
        headers={REQUEST_ID_HEADER: "invalid id with spaces"},
    )
    assert r401.status_code == 401
    assert r401.headers["www-authenticate"] == "Bearer"
    rid_401 = r401.headers[REQUEST_ID_HEADER]
    assert rid_401 != "invalid id with spaces"
    assert uuid.UUID(rid_401).version == 4
    b401 = r401.json()
    assert b401["error"] == "unauthorized"
    assert b401["request_id"] == rid_401
    assert REQUEST_ID_CTX.get() is None

    # 2. Valid incoming X-Request-ID echoed on real 422 without leaking password input
    secret_pw = "short-pw"
    r422 = app_client.post(
        "/api/v1/auth/register",
        headers={REQUEST_ID_HEADER: "req-422-valid.1"},
        json={"full_name": "Ada", "email": "ada@example.com", "password": secret_pw},
    )
    assert r422.status_code == 422
    assert r422.headers[REQUEST_ID_HEADER] == "req-422-valid.1"
    b422 = r422.json()
    assert b422["error"] == "validation_error"
    assert b422["message"] == "Request validation failed"
    assert b422["request_id"] == "req-422-valid.1"
    assert secret_pw not in r422.text
    assert REQUEST_ID_CTX.get() is None

    # 3. Real 429 on /api/v1/auth/login preserves Retry-After and envelope
    email = f"rlint.{uuid.uuid4().hex[:8]}@example.com"
    for _ in range(settings.LOGIN_RATE_LIMIT_ATTEMPTS):
        assert (
            app_client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "wrong passphrase"},
            ).status_code
            == 401
        )
    r429 = app_client.post(
        "/api/v1/auth/login",
        headers={REQUEST_ID_HEADER: "req-429-valid"},
        json={"email": email, "password": "wrong passphrase"},
    )
    assert r429.status_code == 429
    assert int(r429.headers["retry-after"]) >= 1
    assert r429.headers[REQUEST_ID_HEADER] == "req-429-valid"
    b429 = r429.json()
    assert b429["error"] == "too_many_requests"
    assert b429["request_id"] == "req-429-valid"
    assert REQUEST_ID_CTX.get() is None


def test_real_app_db_and_unhandled_500_and_production_traceback_log(
    app_client: TestClient,
    monkeypatch,
    caplog,
) -> None:
    def boom_db(*args, **kwargs):
        raise OperationalError(
            "SELECT * FROM users",
            {},
            Exception("postgres://secret_user:secret_pass@db/atlas_db"),
        )

    def boom_runtime(*args, **kwargs):
        raise RuntimeError("secret-internal-failure-marker")

    # 1. SQLAlchemyError through real /api/v1/auth/login
    monkeypatch.setattr(auth_service, "login_user", boom_db)
    with caplog.at_level(logging.ERROR, logger="atlas.errors"):
        rdb = app_client.post(
            "/api/v1/auth/login",
            headers={REQUEST_ID_HEADER: "req-500-db"},
            json={"email": "a@example.com", "password": "valid passphrase"},
        )
    assert rdb.status_code == 500
    assert rdb.headers[REQUEST_ID_HEADER] == "req-500-db"
    bdb = rdb.json()
    assert bdb["error"] == "database_error"
    assert bdb["message"] == "An internal database error occurred"
    assert bdb["request_id"] == "req-500-db"
    for leaked in ("secret_pass", "postgres://", "SELECT", "Traceback"):
        assert leaked not in rdb.text
    assert REQUEST_ID_CTX.get() is None

    # 2. Unexpected RuntimeError through real /api/v1/auth/login
    caplog.clear()
    monkeypatch.setattr(auth_service, "login_user", boom_runtime)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with caplog.at_level(logging.ERROR, logger="atlas.errors"):
        runh = app_client.post(
            "/api/v1/auth/login",
            headers={REQUEST_ID_HEADER: "req-500-unh"},
            json={"email": "b@example.com", "password": "valid passphrase"},
        )
    assert runh.status_code == 500
    assert runh.headers[REQUEST_ID_HEADER] == "req-500-unh"
    bunh = runh.json()
    assert bunh["error"] == "internal_server_error"
    assert bunh["message"] == "An unexpected internal error occurred"
    assert bunh["request_id"] == "req-500-unh"
    for leaked in ("secret-internal-failure-marker", "Traceback"):
        assert leaked not in runh.text
    assert REQUEST_ID_CTX.get() is None

    # 3. Server-side JSON log contains traceback EVEN when ENVIRONMENT == "production"
    err_records = [r for r in caplog.records if r.name == "atlas.errors"]
    assert len(err_records) >= 1
    formatted = json.loads(JsonLogFormatter().format(err_records[-1]))
    assert formatted["exception_type"] == "RuntimeError"
    assert "traceback" in formatted
    assert "secret-internal-failure-marker" in formatted["traceback"]
