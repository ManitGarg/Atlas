from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


def create_user(db: Session, user: UserCreate) -> User | None:
    """Create a new active user with an Argon2id password hash.

    Returns None when the normalized email is already registered (safe under
    concurrent inserts via IntegrityError handling).
    """
    normalized_email = user.email.strip().lower()
    db_user = User(
        full_name=user.full_name.strip(),
        email=normalized_email,
        hashed_password=hash_password(user.password),
        is_active=True,
    )

    try:
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        return db_user
    except IntegrityError:
        db.rollback()
        return None
    except Exception:
        db.rollback()
        raise


def get_all_users(db: Session) -> list[User]:
    """Return all users (retained temporarily until Stage 3.4 removes listing route)."""
    return list(db.scalars(select(User).order_by(User.id)).all())


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """Fetch a single user by primary key."""
    return db.scalar(select(User).where(User.id == user_id))


def get_user_by_email(db: Session, email: str) -> User | None:
    """Fetch a single user by normalized email address."""
    normalized_email = email.strip().lower()
    return db.scalar(select(User).where(User.email == normalized_email))


def update_user(db: Session, user: User, user_update: UserUpdate) -> User:
    """Update allowed profile fields on an existing user."""
    try:
        if user_update.full_name is not None:
            user.full_name = user_update.full_name.strip()
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise


def revoke_all_user_refresh_tokens(
    db: Session,
    user_id: int,
    reason: str,
    now: datetime,
) -> None:
    """Revoke all unrevoked refresh tokens for a user (caller owns transaction)."""
    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now, revocation_reason=reason)
    )


def deactivate_user(db: Session, user_id: int) -> User | None:
    """Soft-delete a user account and revoke all active refresh-token families."""
    try:
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None:
            return None

        now = datetime.now(timezone.utc)
        if user.is_active:
            user.is_active = False
            user.deactivated_at = now

        revoke_all_user_refresh_tokens(
            db,
            user_id=user.id,
            reason="account_deactivated",
            now=now,
        )
        db.commit()
        db.refresh(user)
        return user
    except Exception:
        db.rollback()
        raise


def delete_user(db: Session, user_id: int) -> User | None:
    """Soft-delete alias preserving import compatibility until Stage 3.4 routes."""
    return deactivate_user(db, user_id)
