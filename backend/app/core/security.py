import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from jose import JWTError, jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

# Primary hasher: Argon2id; fallback: legacy bcrypt for transparent migration on login.
_password_hash = PasswordHash((Argon2Hasher(), BcryptHasher()))

# Precomputed dummy Argon2id hash for timing equalization on missing/inactive users.
_DUMMY_PASSWORD_HASH = _password_hash.hash("atlas-dummy-timing-equalization-value")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id or legacy bcrypt hash."""
    try:
        return _password_hash.verify(plain_password, hashed_password)
    except (UnknownHashError, ValueError, TypeError):
        return False


def verify_and_update_password(
    plain_password: str,
    hashed_password: str,
) -> tuple[bool, str | None]:
    """Verify a password and return an upgraded Argon2id hash when needed."""
    try:
        return _password_hash.verify_and_update(plain_password, hashed_password)
    except (UnknownHashError, ValueError, TypeError):
        return False, None


def verify_dummy_password(plain_password: str) -> bool:
    """Run a constant-cost hash verification for nonexistent/inactive accounts."""
    try:
        _password_hash.verify(plain_password, _DUMMY_PASSWORD_HASH)
    except (UnknownHashError, ValueError, TypeError):
        pass
    return False


def _auth_error() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def create_access_token(
    user_id: int,
    email: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Generate a signed HS256 JWT access token with strict identity claims."""
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise ValueError("user_id must be a positive integer")
    normalized_email = email.strip().lower()
    if not normalized_email:
        raise ValueError("email must not be empty")

    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    expires_at = now + delta

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": normalized_email,
        "type": "access",
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid.uuid4()),
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY.get_secret_value(),
        algorithm=settings.ALGORITHM,
    )


def verify_access_token(token: str) -> dict[str, Any]:
    """Decode and strictly validate an access JWT, returning its payload."""
    if not isinstance(token, str) or not token.strip():
        raise _auth_error()

    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY.get_secret_value(),
            algorithms=[settings.ALGORITHM],
            audience=settings.JWT_AUDIENCE,
            issuer=settings.JWT_ISSUER,
            options={
                "require_exp": True,
                "require_iat": True,
                "require_sub": True,
            },
        )
    except JWTError:
        raise _auth_error()

    if payload.get("type") != "access":
        raise _auth_error()

    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub.isdigit() or int(sub) <= 0:
        raise _auth_error()

    email = payload.get("email")
    if not isinstance(email, str) or not email.strip():
        raise _auth_error()

    jti = payload.get("jti")
    if not isinstance(jti, str) or not jti.strip():
        raise _auth_error()
    try:
        uuid.UUID(jti)
    except ValueError:
        raise _auth_error()

    iat = payload.get("iat")
    exp = payload.get("exp")
    if (
        not isinstance(iat, int)
        or isinstance(iat, bool)
        or not isinstance(exp, int)
        or isinstance(exp, bool)
    ):
        raise _auth_error()

    return payload


def generate_refresh_token() -> str:
    """Generate a cryptographically secure opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute the SHA-256 hex digest of a raw refresh token for DB storage."""
    if not isinstance(raw_token, str) or not raw_token:
        raise ValueError("raw_token must be a non-empty string")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
