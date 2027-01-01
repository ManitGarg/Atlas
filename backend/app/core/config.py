from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised environment-based application settings."""

    APP_NAME: str = "Atlas API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str
    DB_ECHO: bool = False
    DB_USE_NULL_POOL: bool = False

    SECRET_KEY: SecretStr
    ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "atlas-api"
    JWT_AUDIENCE: str = "atlas-api"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1)
    REFRESH_TOKEN_FAMILY_EXPIRE_DAYS: int = Field(default=30, ge=1)

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    LOGIN_RATE_LIMIT_ATTEMPTS: int = Field(default=5, ge=1)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1)
    REFRESH_RATE_LIMIT_ATTEMPTS: int = Field(default=20, ge=1)
    REFRESH_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1)
    RATE_LIMIT_BACKEND: Literal["memory", "upstash"] = "memory"
    UPSTASH_REDIS_REST_URL: str | None = None
    UPSTASH_REDIS_REST_TOKEN: SecretStr | None = None
    RATE_LIMIT_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0)
    RATE_LIMIT_FAIL_OPEN: bool = True
    # Only enable behind a trusted proxy (e.g. Vercel Edge) that overwrites client IP headers.
    TRUSTED_PROXY_HEADERS: bool = False

    # Knowledge file uploads (local disk for dev, private Cloudflare R2 bucket for serverless/prod)
    # Default 4 MB stays under Vercel serverless function request body limits (~4.5 MB).
    STORAGE_BACKEND: Literal["local", "r2"] = "local"
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_BYTES: int = Field(default=4 * 1024 * 1024, ge=1)
    R2_ACCOUNT_ID: str | None = None
    R2_ENDPOINT_URL: str | None = None
    R2_ACCESS_KEY_ID: SecretStr | None = None
    R2_SECRET_ACCESS_KEY: SecretStr | None = None
    R2_BUCKET_NAME: str | None = None
    R2_KEY_PREFIX: str = "knowledge"
    R2_REGION: str = "auto"

    # Gemini AI integration (optional; AI endpoint degrades gracefully if unset)
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, value: list[str]) -> list[str]:
        """Reject wildcard origins (unsafe with allow_credentials=True) and invalid URLs."""
        cleaned: list[str] = []
        for origin in value:
            stripped = origin.strip().rstrip("/")
            if not stripped:
                raise ValueError("CORS_ORIGINS entries must not be empty")
            if stripped == "*":
                raise ValueError(
                    "Wildcard '*' is not allowed in CORS_ORIGINS when credentials are enabled"
                )
            if not (stripped.startswith("http://") or stripped.startswith("https://")):
                raise ValueError(
                    f"CORS origin must start with http:// or https://: {stripped}"
                )
            cleaned.append(stripped)
        return cleaned

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Validate and normalize LOG_LEVEL against standard Python logging levels."""
        normalized = value.strip().upper()
        supported = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in supported:
            raise ValueError(
                f"LOG_LEVEL must be one of: {', '.join(sorted(supported))}"
            )
        return normalized

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Ensure DATABASE_URL is non-empty and normalise legacy postgres:// scheme."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("DATABASE_URL must not be empty")
        if stripped.startswith("postgres://"):
            return "postgresql+psycopg2://" + stripped[len("postgres://"):]
        return stripped

    @field_validator("JWT_ISSUER", "JWT_AUDIENCE")
    @classmethod
    def validate_non_empty_jwt_claim(cls, value: str) -> str:
        """Ensure JWT issuer and audience identifiers are non-empty."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("JWT issuer and audience must not be empty")
        return stripped

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key_length(cls, value: SecretStr) -> SecretStr:
        """Enforce a minimum length of 32 characters for JWT signing secrets."""
        if len(value.get_secret_value().strip()) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return value

    @model_validator(mode="after")
    def validate_refresh_token_windows(self) -> "Settings":
        """Ensure absolute token-family lifetime is >= per-token lifetime."""
        if self.REFRESH_TOKEN_FAMILY_EXPIRE_DAYS < self.REFRESH_TOKEN_EXPIRE_DAYS:
            raise ValueError(
                "REFRESH_TOKEN_FAMILY_EXPIRE_DAYS must be greater than or equal to "
                "REFRESH_TOKEN_EXPIRE_DAYS"
            )
        if self.STORAGE_BACKEND == "r2":
            has_endpoint = bool(
                (self.R2_ENDPOINT_URL and self.R2_ENDPOINT_URL.strip())
                or (self.R2_ACCOUNT_ID and self.R2_ACCOUNT_ID.strip())
            )
            missing = []
            if not has_endpoint:
                missing.append("R2_ACCOUNT_ID or R2_ENDPOINT_URL")
            if not self.R2_BUCKET_NAME or not self.R2_BUCKET_NAME.strip():
                missing.append("R2_BUCKET_NAME")
            if not self.R2_ACCESS_KEY_ID or not self.R2_ACCESS_KEY_ID.get_secret_value().strip():
                missing.append("R2_ACCESS_KEY_ID")
            if not self.R2_SECRET_ACCESS_KEY or not self.R2_SECRET_ACCESS_KEY.get_secret_value().strip():
                missing.append("R2_SECRET_ACCESS_KEY")
            if missing:
                raise ValueError(
                    f"STORAGE_BACKEND='r2' requires: {', '.join(missing)}"
                )
        if self.RATE_LIMIT_BACKEND == "upstash":
            url = (self.UPSTASH_REDIS_REST_URL or "").strip()
            token = (
                self.UPSTASH_REDIS_REST_TOKEN.get_secret_value().strip()
                if self.UPSTASH_REDIS_REST_TOKEN is not None
                else ""
            )
            if not url.startswith("https://"):
                raise ValueError(
                    "RATE_LIMIT_BACKEND='upstash' requires an https:// UPSTASH_REDIS_REST_URL"
                )
            if not token:
                raise ValueError(
                    "RATE_LIMIT_BACKEND='upstash' requires UPSTASH_REDIS_REST_TOKEN"
                )
        return self


settings = Settings()
