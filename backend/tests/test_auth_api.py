"""API integration tests executed exclusively against a disposable PostgreSQL database.

Never connects to `atlas_db`. Uses ATLAS_MIGRATION_ADMIN_URL if set, or derives
the `postgres` maintenance DB URL from Settings.DATABASE_URL.
"""
import os
import subprocess
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token
from app.db.dependencies import get_db
from app.main import app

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
def api_client():
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_auth_api_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_auth_api_")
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
def _reset_rate_limiter():
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _unique_email(prefix: str = "api") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:8]}@example.com"


def _register_and_login(client: TestClient, email: str, password: str, name: str = "Student"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return reg.json(), login.json()


def test_legacy_insecure_routes_absent_from_openapi_and_404(api_client: TestClient) -> None:
    paths = set(api_client.get("/openapi.json").json()["paths"].keys())
    assert "/" in paths
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/refresh" in paths
    assert "/api/v1/auth/logout" in paths
    assert "/api/v1/users/me" in paths

    # Legacy unversioned insecure routes removed
    assert "/users/" not in paths
    assert "/users/login" not in paths
    assert "/users/{user_id}" not in paths
    assert "/api/v1/users/" not in paths
    assert "/api/v1/users/{user_id}" not in paths

    assert api_client.get("/users/").status_code == 404
    assert api_client.get("/users/1").status_code == 404
    assert api_client.delete("/users/1").status_code == 404
    assert api_client.get("/api/v1/users/").status_code == 404


def test_register_duplicate_and_no_password_hash_leak(api_client: TestClient) -> None:
    email = _unique_email("reg")
    pw = "a strong student passphrase"
    resp = api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "  Ada Lovelace  ", "email": f"  {email.upper()} ", "password": pw},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == email
    assert body["full_name"] == "Ada Lovelace"
    assert body["is_active"] is True
    assert "hashed_password" not in body
    assert "password" not in body

    dup = api_client.post(
        "/api/v1/auth/register",
        json={"full_name": "Ada Duplicate", "email": email, "password": pw},
    )
    assert dup.status_code == 409


def test_login_and_users_me_auth_guards(api_client: TestClient) -> None:
    email = _unique_email("me")
    pw = "secure access passphrase"
    user, tokens = _register_and_login(api_client, email, pw, name="Grace")
    assert "hashed_password" not in user
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    # Wrong password returns generic 401
    bad_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "incorrect passphrase"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["detail"] == "Invalid email or password"
    assert "Bearer" in bad_login.headers.get("www-authenticate", "")

    # Missing token -> 401 with WWW-Authenticate: Bearer
    no_auth = api_client.get("/api/v1/users/me")
    assert no_auth.status_code == 401
    assert no_auth.headers.get("www-authenticate") == "Bearer"

    # Malformed / expired tokens -> 401
    bad_tok = api_client.get(
        "/api/v1/users/me", headers={"Authorization": "Bearer not.a.token"}
    )
    assert bad_tok.status_code == 401

    expired = create_access_token(
        user_id=user["id"],
        email=email,
        expires_delta=timedelta(seconds=-10),
    )
    exp_resp = api_client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"}
    )
    assert exp_resp.status_code == 401

    # Valid token accesses and updates only current user
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = api_client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]
    assert "hashed_password" not in me.json()

    upd = api_client.put(
        "/api/v1/users/me",
        headers=headers,
        json={"full_name": "  Grace Hopper  "},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Grace Hopper"
    assert "hashed_password" not in upd.json()


def test_refresh_rotation_reuse_logout_and_deactivation(api_client: TestClient) -> None:
    email = _unique_email("flow")
    pw = "refresh flow passphrase"
    _, tokens1 = _register_and_login(api_client, email, pw)

    # Rotate once
    rot = api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens1["refresh_token"]}
    )
    assert rot.status_code == 200
    tokens2 = rot.json()
    assert tokens2["refresh_token"] != tokens1["refresh_token"]

    # Reuse old token -> 401 and entire family revoked
    reused = api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens1["refresh_token"]}
    )
    assert reused.status_code == 401
    after_reuse = api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens2["refresh_token"]}
    )
    assert after_reuse.status_code == 401

    # Logout is idempotent and revokes its family
    login2 = api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": pw}
    ).json()
    assert api_client.post(
        "/api/v1/auth/logout", json={"refresh_token": login2["refresh_token"]}
    ).status_code == 204
    assert api_client.post(
        "/api/v1/auth/logout", json={"refresh_token": login2["refresh_token"]}
    ).status_code == 204
    assert api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login2["refresh_token"]}
    ).status_code == 401

    # Account deactivation revokes tokens and blocks /users/me, login, and refresh
    login3 = api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": pw}
    ).json()
    headers3 = {"Authorization": f"Bearer {login3['access_token']}"}
    assert api_client.delete("/api/v1/users/me", headers=headers3).status_code == 204
    assert api_client.get("/api/v1/users/me", headers=headers3).status_code == 401
    assert api_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login3["refresh_token"]}
    ).status_code == 401
    assert api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": pw}
    ).status_code == 401


def test_login_and_refresh_rate_limits_return_429_with_retry_after(
    api_client: TestClient,
) -> None:
    email = _unique_email("rl")
    for _ in range(settings.LOGIN_RATE_LIMIT_ATTEMPTS):
        resp = api_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong passphrase"},
        )
        assert resp.status_code == 401
    limited_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": email.upper(), "password": "wrong passphrase"},
    )
    assert limited_login.status_code == 429
    assert int(limited_login.headers["retry-after"]) >= 1

    for _ in range(settings.REFRESH_RATE_LIMIT_ATTEMPTS):
        resp = api_client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid-token"},
        )
        assert resp.status_code == 401
    limited_refresh = api_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": "invalid-token"},
    )
    assert limited_refresh.status_code == 429
    assert int(limited_refresh.headers["retry-after"]) >= 1
