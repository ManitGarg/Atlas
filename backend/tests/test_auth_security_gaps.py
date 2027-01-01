"""Targeted security regression and gap-coverage tests for Batch 3.

Covers:
- Inactive user follows the dummy-verification path on login.
- Valid JWT pointing to a nonexistent user_id is rejected with 401.
- Cross-user isolation: supplying another user's id/user_id in body or query
  params never accesses or modifies the other user's profile.
- Rate-limiter per-email isolation, window expiry reset, and thread safety.
"""
import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.rate_limit import InMemoryRateLimiter, rate_limiter
from app.core.security import create_access_token
from app.db.dependencies import get_db
from app.main import app
from app.schemas.auth import LoginRequest, RegisterRequest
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
def security_env():
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_auth_sec_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_auth_sec_")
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
        with TestClient(app) as client:
            yield client, factory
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


def test_inactive_user_triggers_dummy_password_verification(
    security_env, monkeypatch
) -> None:
    _, factory = security_env
    email = f"inactive.{uuid.uuid4().hex[:8]}@example.com"
    pw = "inactive user passphrase"

    with factory() as db:
        user = auth_service.register_user(
            db, RegisterRequest(full_name="Inactive User", email=email, password=pw)
        )
        assert user is not None
        auth_service.deactivate_account(db, user.id)

        calls = {"count": 0}
        orig_dummy = auth_service.verify_dummy_password

        def tracked_dummy(plain: str) -> bool:
            calls["count"] += 1
            return orig_dummy(plain)

        monkeypatch.setattr(auth_service, "verify_dummy_password", tracked_dummy)
        with pytest.raises(auth_service.AuthenticationError) as exc:
            auth_service.login_user(db, LoginRequest(email=email, password=pw))
        assert str(exc.value) == "Invalid email or password"
        assert calls["count"] == 1


def test_valid_jwt_for_nonexistent_user_rejected(security_env) -> None:
    client, _ = security_env
    orphan_token = create_access_token(user_id=999999, email="ghost@example.com")
    resp = client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {orphan_token}"}
    )
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


def test_user_cannot_access_or_modify_other_user_via_supplied_ids(security_env) -> None:
    client, _ = security_env
    pw = "shared test passphrase"
    email_a = f"usera.{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"userb.{uuid.uuid4().hex[:8]}@example.com"

    user_a = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Alice", "email": email_a, "password": pw},
    ).json()
    user_b = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Bob", "email": email_b, "password": pw},
    ).json()

    tok_a = client.post(
        "/api/v1/auth/login", json={"email": email_a, "password": pw}
    ).json()["access_token"]
    tok_b = client.post(
        "/api/v1/auth/login", json={"email": email_b, "password": pw}
    ).json()["access_token"]

    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    # Supplying Bob's id in query params still returns Alice
    get_resp = client.get(
        f"/api/v1/users/me?user_id={user_b['id']}&id={user_b['id']}",
        headers=headers_a,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == user_a["id"]

    # Supplying Bob's id in body & query params only updates Alice
    put_resp = client.put(
        f"/api/v1/users/me?user_id={user_b['id']}",
        headers=headers_a,
        json={"id": user_b["id"], "user_id": user_b["id"], "full_name": "Alice Updated"},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["id"] == user_a["id"]
    assert put_resp.json()["full_name"] == "Alice Updated"

    # Bob's profile remains completely untouched
    bob_check = client.get("/api/v1/users/me", headers=headers_b)
    assert bob_check.status_code == 200
    assert bob_check.json()["full_name"] == "Bob"


def test_login_rate_limit_isolated_per_normalized_email(security_env) -> None:
    client, _ = security_env
    email_a = f"rla.{uuid.uuid4().hex[:8]}@example.com"
    email_b = f"rlb.{uuid.uuid4().hex[:8]}@example.com"

    for _ in range(settings.LOGIN_RATE_LIMIT_ATTEMPTS):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": email_a, "password": "wrong passphrase"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email_a.upper(), "password": "wrong passphrase"},
        ).status_code
        == 429
    )
    # Different email from the same IP is NOT blocked by email_a's bucket
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email_b, "password": "wrong passphrase"},
        ).status_code
        == 401
    )


def test_rate_limiter_window_expiry_and_thread_safety() -> None:
    # Window expiry permits requests again
    limiter = InMemoryRateLimiter()
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=0.2) is None
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=0.2) is None
    retry_after = limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=0.2)
    assert retry_after is not None and retry_after >= 1
    time.sleep(0.25)
    assert limiter.check("login:1.2.3.4:a@b.com", limit=2, window_seconds=0.2) is None

    # Thread safety under concurrent bursts
    concurrent_limiter = InMemoryRateLimiter()
    allowed_limit = 5

    def attempt(_: int) -> bool:
        return (
            concurrent_limiter.check("refresh:1.2.3.4", limit=allowed_limit, window_seconds=60)
            is None
        )

    with ThreadPoolExecutor(max_workers=10) as pool:
        outcomes = list(pool.map(attempt, range(25)))

    assert outcomes.count(True) == allowed_limit
    assert outcomes.count(False) == 20
