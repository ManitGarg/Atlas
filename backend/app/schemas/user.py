from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

MAX_EMAIL_LENGTH = 254
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_BYTES = 1024
MIN_FULL_NAME_LENGTH = 1
MAX_FULL_NAME_LENGTH = 120


def normalize_email(value: object) -> object:
    """Trim and lowercase string email inputs prior to EmailStr validation."""
    if isinstance(value, str):
        return value.strip().lower()
    return value


def strip_text(value: object) -> object:
    """Trim surrounding whitespace from string inputs."""
    if isinstance(value, str):
        return value.strip()
    return value


def validate_new_password(value: str) -> str:
    """Enforce minimum character length and maximum UTF-8 encoded byte size.

    Long passphrases are encouraged; arbitrary character composition rules are
    intentionally not imposed.
    """
    if len(value) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters long")
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must not exceed {MAX_PASSWORD_BYTES} UTF-8 bytes")
    return value


def validate_login_password(value: str) -> str:
    """Bound login password input size safely without rejecting legacy shorter passwords."""
    if not value:
        raise ValueError("Password must not be empty")
    if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Password must not exceed {MAX_PASSWORD_BYTES} UTF-8 bytes")
    return value


NormalizedEmail = Annotated[EmailStr, Field(max_length=MAX_EMAIL_LENGTH)]
FullName = Annotated[str, Field(min_length=MIN_FULL_NAME_LENGTH, max_length=MAX_FULL_NAME_LENGTH)]


class UserCreate(BaseModel):
    """Input schema for user registration."""

    full_name: FullName
    email: NormalizedEmail
    password: str

    @field_validator("full_name", mode="before")
    @classmethod
    def _trim_full_name(cls, value: object) -> object:
        return strip_text(value)

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        return validate_new_password(value)


class UserLogin(BaseModel):
    """Input schema for user login."""

    email: NormalizedEmail
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        return validate_login_password(value)


class UserUpdate(BaseModel):
    """Input schema for updating the authenticated user's profile."""

    full_name: FullName | None = None

    @field_validator("full_name", mode="before")
    @classmethod
    def _trim_full_name(cls, value: object) -> object:
        return strip_text(value)


class UserResponse(BaseModel):
    """Public user representation (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    is_active: bool
    created_at: datetime
