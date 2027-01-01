import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from jose import jwt
from pydantic import ValidationError
from pwdlib import PasswordHash
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_access_token,
    verify_and_update_password,
    verify_dummy_password,
    verify_password,
)
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.user import UserCreate, UserResponse, UserUpdate


# ---------------------------------------------------------------------------
# Password hashing & legacy bcrypt migration
# ---------------------------------------------------------------------------


def test_argon2id_hash_and_verify() -> None:
    pw = "correct horse battery staple"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong passphrase", hashed) is False


def test_legacy_bcrypt_verification_and_argon2id_upgrade() -> None:
    bcrypt_only = PasswordHash((BcryptHasher(),))
    legacy_hash = bcrypt_only.hash("legacy passphrase")
    assert legacy_hash.startswith("$2b$")

    assert verify_password("legacy passphrase", legacy_hash) is True
    assert verify_password("wrong passphrase", legacy_hash) is False

    valid, updated = verify_and_update_password("legacy passphrase", legacy_hash)
    assert valid is True
    assert updated is not None
    assert updated.startswith("$argon2id$")
    assert verify_password("legacy passphrase", updated) is True

    # Already-Argon2id hash does not request update
    valid2, updated2 = verify_and_update_password("legacy passphrase", updated)
    assert valid2 is True
    assert updated2 is None


def test_unknown_hash_and_dummy_verification() -> None:
    assert verify_password("anything", "not-a-valid-hash") is False
    assert verify_and_update_password("anything", "not-a-valid-hash") == (False, None)
    assert verify_dummy_password("anything") is False


# ---------------------------------------------------------------------------
# User & Auth Pydantic 2 schemas
# ---------------------------------------------------------------------------


def test_user_and_auth_schema_normalization_and_password_policy() -> None:
    # Lowercase passphrase without uppercase/numbers/symbols is accepted
    user = UserCreate(
        full_name="  Ada Lovelace  ",
        email="  Ada.Lovelace@Example.COM  ",
        password="simple long passphrase",
    )
    assert user.full_name == "Ada Lovelace"
    assert user.email == "ada.lovelace@example.com"

    # Reject short password (< 12 chars)
    with pytest.raises(ValidationError):
        UserCreate(full_name="Ada", email="ada@example.com", password="short")

    # Reject whitespace-only full_name or > 120 chars
    with pytest.raises(ValidationError):
        UserCreate(full_name="   ", email="ada@example.com", password="long enough pass")
    with pytest.raises(ValidationError):
        UserCreate(full_name="A" * 121, email="ada@example.com", password="long enough pass")

    # UTF-8 byte limit (257 * 4-byte emoji = 1028 bytes > 1024 bytes, though only 257 chars)
    with pytest.raises(ValidationError):
        UserCreate(full_name="Ada", email="ada@example.com", password="🔐" * 257)

    # Exactly 1024 UTF-8 bytes is accepted
    exact = UserCreate(full_name="Ada", email="ada@example.com", password="🔐" * 256)
    assert len(exact.password.encode("utf-8")) == 1024

    # Email > 254 chars rejected
    with pytest.raises(ValidationError):
        UserCreate(
            full_name="Ada",
            email=f"{'a' * 245}@example.com",
            password="long enough pass",
        )

    # Login normalizes email and accepts legacy shorter passwords while bounding bytes
    login = LoginRequest(email="  USER@Example.com ", password="short")
    assert login.email == "user@example.com"
    with pytest.raises(ValidationError):
        LoginRequest(email="user@example.com", password="x" * 1025)

    # RegisterRequest mirrors UserCreate; UserUpdate trims full_name
    reg = RegisterRequest(
        full_name="  Bob  ",
        email="BOB@Example.com",
        password="another valid passphrase",
    )
    assert reg.email == "bob@example.com"
    upd = UserUpdate(full_name="  Bobby  ")
    assert upd.full_name == "Bobby"

    # TokenResponse / RefreshTokenRequest / LogoutRequest exclude internal DB fields
    assert set(TokenResponse.model_fields.keys()) == {
        "access_token",
        "refresh_token",
        "token_type",
        "expires_in",
    }
    assert RefreshTokenRequest(refresh_token="abc").refresh_token == "abc"
    assert LogoutRequest(refresh_token="abc").refresh_token == "abc"

    # UserResponse never exposes hashed_password
    assert "hashed_password" not in UserResponse.model_fields
    resp = UserResponse.model_validate(
        {
            "id": 1,
            "full_name": "Ada",
            "email": "ada@example.com",
            "hashed_password": "secret",
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        }
    )
    assert "hashed_password" not in resp.model_dump()


# ---------------------------------------------------------------------------
# JWT creation and strict validation
# ---------------------------------------------------------------------------


def _encode(overrides: dict | None = None, key: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "42",
        "email": "ada@example.com",
        "type": "access",
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
        "jti": str(uuid.uuid4()),
    }
    if overrides:
        for k, v in overrides.items():
            if v is None:
                payload.pop(k, None)
            else:
                payload[k] = v
    return jwt.encode(
        payload,
        key if key is not None else settings.SECRET_KEY.get_secret_value(),
        algorithm=settings.ALGORITHM,
    )


def _assert_401(token: str) -> None:
    with pytest.raises(HTTPException) as exc:
        verify_access_token(token)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid or expired token"


def test_jwt_create_and_verify_success() -> None:
    token = create_access_token(user_id=7, email="  Ada@Example.COM ")
    payload = verify_access_token(token)
    assert payload["sub"] == "7"
    assert payload["email"] == "ada@example.com"
    assert payload["type"] == "access"
    assert payload["iss"] == settings.JWT_ISSUER
    assert payload["aud"] == settings.JWT_AUDIENCE
    assert isinstance(payload["iat"], int)
    assert isinstance(payload["exp"], int)
    assert uuid.UUID(payload["jti"])


def test_jwt_rejects_expired_malformed_and_bad_claims() -> None:
    past = datetime.now(timezone.utc) - timedelta(minutes=5)
    _assert_401("")
    _assert_401("not.a.jwt")
    _assert_401(_encode({"exp": int(past.timestamp())}))
    _assert_401(_encode(key="z" * 40))
    _assert_401(_encode({"iss": "wrong-issuer"}))
    _assert_401(_encode({"aud": "wrong-audience"}))
    _assert_401(_encode({"type": "refresh"}))
    _assert_401(_encode({"iat": None}))
    _assert_401(_encode({"jti": "not-a-uuid"}))
    _assert_401(_encode({"email": "   "}))


@pytest.mark.parametrize("bad_sub", [None, "", "abc", "0", "-5", 42])
def test_jwt_rejects_invalid_subject_claims(bad_sub: object) -> None:
    _assert_401(_encode({"sub": bad_sub}))


# ---------------------------------------------------------------------------
# Opaque refresh-token helpers
# ---------------------------------------------------------------------------


def test_refresh_token_generation_and_sha256_hashing() -> None:
    t1 = generate_refresh_token()
    t2 = generate_refresh_token()
    assert t1 != t2
    assert len(t1) >= 64

    h1 = hash_refresh_token(t1)
    assert h1 == hash_refresh_token(t1)
    assert h1 != t1
    assert len(h1) == 64
    assert all(ch in "0123456789abcdef" for ch in h1)

    with pytest.raises(ValueError):
        hash_refresh_token("")
