from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.user import UserCreate, UserLogin


class RegisterRequest(UserCreate):
    """Authentication registration request schema."""


class LoginRequest(UserLogin):
    """Authentication login request schema."""


class RefreshTokenRequest(BaseModel):
    """Refresh-token rotation request schema."""

    refresh_token: str = Field(min_length=1, max_length=512)


class LogoutRequest(BaseModel):
    """Logout request schema (revokes the presented refresh-token family)."""

    refresh_token: str = Field(min_length=1, max_length=512)


class TokenResponse(BaseModel):
    """Public token pair response (excludes internal DB identifiers and hashes)."""

    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(ge=1)
