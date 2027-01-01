"""Authentication service integration tests on a disposable PostgreSQL database.

Never connects to `atlas_db`. Uses ATLAS_MIGRATION_ADMIN_URL if set, or derives
the `postgres` maintenance DB URL from Settings.DATABASE_URL.
"""
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker

from app.core.security import hash_refresh_token, verify_access_token
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services import auth_service, user_service

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _admin_url() -> URL:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    if override:
        url = make_url(override)
    else:
        from app.core.config import settings

        url = make_url(settings.DATABASE_URL)
    return url.set(database="postgres")


def _app_db_name() -> str | None:
    override = os.environ.get("ATLAS_MIGRATION_ADMIN_URL", "").strip()
    if override:
        return None
    from app.core.config import settings

    return make_url(settings.DATABASE_URL).database


@pytest.fixture(scope="module")
def test_session_factory():
    admin = _admin_url()
    app_db = _app_db_name()
    db_name = f"atlas_auth_svc_{uuid.uuid4().hex[:10]}"
    assert db_name.startswith("atlas_auth_svc_")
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
    try:
        yield factory
    finally:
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


def _unique_email(prefix: str = "user") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:8]}@example.com"


def test_register_success_and_duplicate_email(test_session_factory) -> None:
    email = _unique_email("reg")
    payload = RegisterRequest(
        full_name="  Ada Lovelace  ",
        email=f"  {email.upper()}  ",
        password="correct horse battery staple",
    )
    with test_session_factory() as db:
        created = auth_service.register_user(db, payload)
        assert created is not None
        assert created.email == email
        assert created.is_active is True
        assert created.hashed_password.startswith("$argon2id$")

        duplicate = auth_service.register_user(db, payload)
        assert duplicate is None


def test_concurrent_duplicate_registration(test_session_factory) -> None:
    email = _unique_email("conc_reg")
    payload = RegisterRequest(
        full_name="Concurrent User",
        email=email,
        password="a very strong passphrase",
    )

    def attempt(_: int) -> bool:
        with test_session_factory() as db:
            return auth_service.register_user(db, payload) is not None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))

    assert results.count(True) == 1
    assert results.count(False) == 1


def test_login_success_and_invalid_credentials(test_session_factory, monkeypatch) -> None:
    email = _unique_email("login")
    pw = "my long secure passphrase"
    with test_session_factory() as db:
        user = auth_service.register_user(
            db, RegisterRequest(full_name="Login User", email=email, password=pw)
        )
        assert user is not None

        tokens = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        claims = verify_access_token(tokens.access_token)
        assert claims["sub"] == str(user.id)
        assert claims["email"] == email

        # Raw refresh token is NOT stored; only SHA-256 hash is stored
        rt = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(tokens.refresh_token)
            )
        )
        assert rt is not None
        assert rt.token_hash != tokens.refresh_token

        # Wrong password rejected generically
        with pytest.raises(auth_service.AuthenticationError) as exc_pw:
            auth_service.login_user(db, LoginRequest(email=email, password="wrong passphrase"))
        assert str(exc_pw.value) == "Invalid email or password"

        # Missing user exercises dummy verification and returns identical error
        dummy_called = {"count": 0}
        orig_dummy = auth_service.verify_dummy_password

        def tracked_dummy(p: str) -> bool:
            dummy_called["count"] += 1
            return orig_dummy(p)

        monkeypatch.setattr(auth_service, "verify_dummy_password", tracked_dummy)
        with pytest.raises(auth_service.AuthenticationError) as exc_missing:
            auth_service.login_user(
                db, LoginRequest(email=_unique_email("missing"), password="any passphrase")
            )
        assert str(exc_missing.value) == "Invalid email or password"
        assert dummy_called["count"] == 1


def test_bcrypt_hash_upgraded_on_login(test_session_factory) -> None:
    email = _unique_email("bcrypt")
    pw = "legacy bcrypt passphrase"
    legacy_hash = PasswordHash((BcryptHasher(),)).hash(pw)
    assert legacy_hash.startswith("$2b$")

    with test_session_factory() as db:
        db.add(User(full_name="Legacy", email=email, hashed_password=legacy_hash, is_active=True))
        db.commit()

        auth_service.login_user(db, LoginRequest(email=email, password=pw))
        refreshed = user_service.get_user_by_email(db, email)
        assert refreshed is not None
        assert refreshed.hashed_password.startswith("$argon2id$")


def test_refresh_rotation_reuse_detection_and_family_expiry(test_session_factory) -> None:
    email = _unique_email("refresh")
    pw = "rotation test passphrase"
    with test_session_factory() as db:
        auth_service.register_user(
            db, RegisterRequest(full_name="Refresh User", email=email, password=pw)
        )
        pair1 = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        pair2 = auth_service.refresh_tokens(db, pair1.refresh_token)
        assert pair2.refresh_token != pair1.refresh_token

        r1 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair1.refresh_token)
            )
        )
        r2 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair2.refresh_token)
            )
        )
        assert r1 is not None and r2 is not None
        assert r1.family_id == r2.family_id
        assert r1.consumed_at is not None
        assert r1.replaced_by_token_id == r2.id
        assert r2.parent_token_id == r1.id

        # Reusing consumed token pair1 revokes the entire family (including active pair2)
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, pair1.refresh_token)
        db.expire_all()
        r2_after = db.scalar(select(RefreshToken).where(RefreshToken.id == r2.id))
        assert r2_after is not None
        assert r2_after.revoked_at is not None
        assert r2_after.revocation_reason == "reuse_detected"

        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, pair2.refresh_token)

        # Expired token rejected
        pair3 = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        r3 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair3.refresh_token)
            )
        )
        assert r3 is not None
        r3.issued_at = datetime.now(timezone.utc) - timedelta(days=10)
        r3.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, pair3.refresh_token)

        # Absolute family expiry enforced even when sliding window would exceed it
        pair4 = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        r4 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair4.refresh_token)
            )
        )
        assert r4 is not None
        r4.issued_at = datetime.now(timezone.utc) - timedelta(days=31)
        r4.expires_at = datetime.now(timezone.utc) - timedelta(seconds=2)
        r4.family_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, pair4.refresh_token)

        # Capping new token expiry to family_expires_at
        pair5 = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        r5 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair5.refresh_token)
            )
        )
        assert r5 is not None
        cap = datetime.now(timezone.utc) + timedelta(hours=2)
        r5.expires_at = cap
        r5.family_expires_at = cap
        db.commit()
        pair6 = auth_service.refresh_tokens(db, pair5.refresh_token)
        r6 = db.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == hash_refresh_token(pair6.refresh_token)
            )
        )
        assert r6 is not None
        assert r6.expires_at <= r5.family_expires_at


def test_concurrent_refresh_rotation_allows_only_one_success(test_session_factory) -> None:
    email = _unique_email("conc_ref")
    pw = "concurrent refresh passphrase"
    with test_session_factory() as db:
        auth_service.register_user(
            db, RegisterRequest(full_name="Conc Refresh", email=email, password=pw)
        )
        pair = auth_service.login_user(db, LoginRequest(email=email, password=pw))

    def try_refresh(_: int) -> bool:
        with test_session_factory() as db:
            try:
                auth_service.refresh_tokens(db, pair.refresh_token)
                return True
            except auth_service.AuthenticationError:
                return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(try_refresh, range(2)))

    assert results.count(True) == 1
    assert results.count(False) == 1


def test_logout_idempotent_and_deactivation_revokes_all(test_session_factory) -> None:
    email = _unique_email("deact")
    pw = "deactivation test passphrase"
    with test_session_factory() as db:
        user = auth_service.register_user(
            db, RegisterRequest(full_name="Deact User", email=email, password=pw)
        )
        assert user is not None

        p1 = auth_service.login_user(db, LoginRequest(email=email, password=pw))
        p2 = auth_service.login_user(db, LoginRequest(email=email, password=pw))

        # Logout revokes only p1's family and is idempotent
        auth_service.logout_user(db, p1.refresh_token)
        auth_service.logout_user(db, p1.refresh_token)
        auth_service.logout_user(db, "nonexistent-token-value")
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, p1.refresh_token)

        # p2 remains valid until account deactivation
        p2_rot = auth_service.refresh_tokens(db, p2.refresh_token)

        deactivated = auth_service.deactivate_account(db, user.id)
        assert deactivated is not None
        assert deactivated.is_active is False
        assert deactivated.deactivated_at is not None

        # User row still exists (no hard delete)
        assert user_service.get_user_by_id(db, user.id) is not None

        # Inactive user cannot login or refresh
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.login_user(db, LoginRequest(email=email, password=pw))
        with pytest.raises(auth_service.AuthenticationError):
            auth_service.refresh_tokens(db, p2_rot.refresh_token)


def test_login_rollback_on_token_issuance_failure(test_session_factory, monkeypatch) -> None:
    email = _unique_email("rollback")
    pw = "rollback test passphrase"
    legacy_hash = PasswordHash((BcryptHasher(),)).hash(pw)
    with test_session_factory() as db:
        db.add(User(full_name="Rollback", email=email, hashed_password=legacy_hash, is_active=True))
        db.commit()

        def boom(*args, **kwargs):
            raise RuntimeError("simulated issuance failure")

        monkeypatch.setattr(auth_service, "create_access_token", boom)
        with pytest.raises(RuntimeError, match="simulated issuance failure"):
            auth_service.login_user(db, LoginRequest(email=email, password=pw))

        # Neither bcrypt upgrade nor refresh token row was persisted
        refreshed = user_service.get_user_by_email(db, email)
        assert refreshed is not None
        assert refreshed.hashed_password == legacy_hash
        tokens = db.scalars(
            select(RefreshToken).where(RefreshToken.user_id == refreshed.id)
        ).all()
        assert tokens == []
