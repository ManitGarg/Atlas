import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    verify_and_update_password,
    verify_dummy_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.services.user_service import create_user, deactivate_user

_INVALID_CREDENTIALS_MSG = "Invalid email or password"
_INVALID_TOKEN_MSG = "Invalid or expired token"


class AuthenticationError(Exception):
    """Generic authentication failure safe to surface to API callers."""


def _revoke_family(
    db: Session,
    family_id: uuid.UUID,
    reason: str,
    now: datetime,
) -> None:
    """Revoke every unrevoked token in a family (caller owns transaction)."""
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == family_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now, revocation_reason=reason)
    )


def _issue_token_pair(
    db: Session,
    user: User,
    *,
    family_id: uuid.UUID,
    family_expires_at: datetime,
    now: datetime,
    parent_token_id: int | None = None,
) -> tuple[TokenResponse, RefreshToken]:
    """Create access JWT + persisted hashed opaque refresh token (no commit)."""
    sliding_expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    expires_at = min(sliding_expires_at, family_expires_at)

    raw_refresh = generate_refresh_token()
    token_hash = hash_refresh_token(raw_refresh)

    refresh_record = RefreshToken(
        user_id=user.id,
        family_id=family_id,
        token_hash=token_hash,
        parent_token_id=parent_token_id,
        issued_at=now,
        expires_at=expires_at,
        family_expires_at=family_expires_at,
    )
    db.add(refresh_record)
    db.flush()

    access_token = create_access_token(user_id=user.id, email=user.email)
    response = TokenResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    return response, refresh_record


def register_user(db: Session, payload: RegisterRequest) -> User | None:
    """Register a new active user; returns None if normalized email already exists."""
    return create_user(db, payload)


def login_user(db: Session, payload: LoginRequest) -> TokenResponse:
    """Authenticate a user, transparently upgrade legacy bcrypt hashes, and issue tokens."""
    normalized_email = payload.email.strip().lower()
    try:
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not user.is_active:
            verify_dummy_password(payload.password)
            raise AuthenticationError(_INVALID_CREDENTIALS_MSG)

        is_valid, updated_hash = verify_and_update_password(
            payload.password,
            user.hashed_password,
        )
        if not is_valid:
            raise AuthenticationError(_INVALID_CREDENTIALS_MSG)

        if updated_hash is not None:
            user.hashed_password = updated_hash

        now = datetime.now(timezone.utc)
        family_expires_at = now + timedelta(
            days=settings.REFRESH_TOKEN_FAMILY_EXPIRE_DAYS
        )
        token_response, _ = _issue_token_pair(
            db,
            user,
            family_id=uuid.uuid4(),
            family_expires_at=family_expires_at,
            now=now,
        )
        db.commit()
        return token_response
    except AuthenticationError:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def refresh_tokens(db: Session, raw_refresh_token: str) -> TokenResponse:
    """Rotate an opaque refresh token atomically with row locking and reuse detection."""
    try:
        token_hash = hash_refresh_token(raw_refresh_token)
    except ValueError as exc:
        raise AuthenticationError(_INVALID_TOKEN_MSG) from exc

    try:
        record = db.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        if record is None:
            raise AuthenticationError(_INVALID_TOKEN_MSG)

        now = datetime.now(timezone.utc)

        # Reuse of an already-rotated token compromises the entire session family.
        if record.consumed_at is not None:
            _revoke_family(db, record.family_id, "reuse_detected", now)
            db.commit()
            raise AuthenticationError(_INVALID_TOKEN_MSG)

        if (
            record.revoked_at is not None
            or record.expires_at <= now
            or record.family_expires_at <= now
        ):
            raise AuthenticationError(_INVALID_TOKEN_MSG)

        user = db.scalar(
            select(User).where(User.id == record.user_id).with_for_update()
        )
        if user is None or not user.is_active:
            _revoke_family(db, record.family_id, "account_deactivated", now)
            db.commit()
            raise AuthenticationError(_INVALID_TOKEN_MSG)

        token_response, new_record = _issue_token_pair(
            db,
            user,
            family_id=record.family_id,
            family_expires_at=record.family_expires_at,
            now=now,
            parent_token_id=record.id,
        )
        record.consumed_at = now
        record.replaced_by_token_id = new_record.id
        record.revocation_reason = "rotated"

        db.commit()
        return token_response
    except AuthenticationError:
        # Preserve intentional revocation commits already flushed above.
        if db.in_transaction():
            db.rollback()
        raise
    except Exception:
        db.rollback()
        raise


def logout_user(db: Session, raw_refresh_token: str) -> None:
    """Idempotently revoke the refresh-token family for the presented token."""
    if not isinstance(raw_refresh_token, str) or not raw_refresh_token.strip():
        return

    token_hash = hash_refresh_token(raw_refresh_token)
    try:
        record = db.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        if record is None:
            return

        now = datetime.now(timezone.utc)
        _revoke_family(db, record.family_id, "logout", now)
        db.commit()
    except Exception:
        db.rollback()
        raise


def deactivate_account(db: Session, user_id: int) -> User | None:
    """Soft-delete a user account and revoke all of its refresh-token families."""
    return deactivate_user(db, user_id)
