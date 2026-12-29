"""
Vibely Backend - Configuration

Centralised, type-safe application settings loaded from environment
variables / a .env file via pydantic-settings.

No connection logic, authentication logic, or business logic lives here.
Only application configuration is defined in this module.

Usage:
    from app.config import settings
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import List, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide settings populated from environment variables."""

    # -----------------------------------------------------------------------
    # Pydantic Settings Configuration
    # -----------------------------------------------------------------------

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # -----------------------------------------------------------------------
    # App Identity
    # -----------------------------------------------------------------------

    APP_NAME: str = "Vibely"
    APP_VERSION: str = "1.0.0"

    ENVIRONMENT: Literal[
        "development",
        "staging",
        "production",
    ] = "development"

    DEBUG: bool = False
    ENABLE_DOCS: bool = True

    LOG_LEVEL: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    # -----------------------------------------------------------------------
    # CORS / Frontend URLs
    # -----------------------------------------------------------------------

    CORS_ORIGINS: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    FRONTEND_URL: str = "http://localhost:5173"
    API_BASE_URL: str = "http://localhost:8000"

    # -----------------------------------------------------------------------
    # Database
    # -----------------------------------------------------------------------

    DATABASE_URL: str

    # -----------------------------------------------------------------------
    # Authentication / JWT
    # -----------------------------------------------------------------------

    JWT_SECRET_KEY: str

    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # -----------------------------------------------------------------------
    # Cloudinary
    # -----------------------------------------------------------------------

    # Optional for now so the backend can run before Cloudinary integration
    # is configured.
    CLOUDINARY_CLOUD_NAME: str | None = None
    CLOUDINARY_API_KEY: str | None = None
    CLOUDINARY_API_SECRET: str | None = None

    # -----------------------------------------------------------------------
    # Gemini AI
    # -----------------------------------------------------------------------

    GEMINI_API_KEY: str | None = None

    # -----------------------------------------------------------------------
    # WebSockets
    # -----------------------------------------------------------------------

    WS_HEARTBEAT_INTERVAL_SECONDS: int = 30

    WS_MAX_CONNECTIONS_PER_USER: int = 5

    # -----------------------------------------------------------------------
    # File Uploads
    # -----------------------------------------------------------------------

    MAX_IMAGE_UPLOAD_MB: int = 10

    MAX_VIDEO_UPLOAD_MB: int = 100

    ALLOWED_IMAGE_MIME_TYPES: List[str] = Field(
        default_factory=lambda: [
            "image/jpeg",
            "image/png",
            "image/webp",
            "image/gif",
        ]
    )

    ALLOWED_VIDEO_MIME_TYPES: List[str] = Field(
        default_factory=lambda: [
            "video/mp4",
            "video/quicktime",
            "video/webm",
        ]
    )

    # -----------------------------------------------------------------------
    # Pagination
    # -----------------------------------------------------------------------

    DEFAULT_PAGE_SIZE: int = 20

    MAX_PAGE_SIZE: int = 100

    # -----------------------------------------------------------------------
    # Rate Limiting
    # -----------------------------------------------------------------------

    RATE_LIMIT_REQUESTS: int = 100

    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # -----------------------------------------------------------------------
    # Validators
    # -----------------------------------------------------------------------

    @field_validator(
        "CORS_ORIGINS",
        "ALLOWED_IMAGE_MIME_TYPES",
        "ALLOWED_VIDEO_MIME_TYPES",
        mode="before",
    )
    @classmethod
    def parse_list_values(
        cls,
        value: str | List[str],
    ) -> List[str]:
        """
        Accept both:

        1. JSON array:
           ["image/jpeg", "image/png"]

        2. Comma-separated string:
           image/jpeg,image/png
        """

        if isinstance(value, list):
            return [
                str(item).strip()
                for item in value
                if str(item).strip()
            ]

        if isinstance(value, str):
            value = value.strip()

            if not value:
                return []

            # Try JSON first.
            try:
                parsed = json.loads(value)

                if isinstance(parsed, list):
                    return [
                        str(item).strip()
                        for item in parsed
                        if str(item).strip()
                    ]
            except json.JSONDecodeError:
                pass

            # Fallback to comma-separated values.
            return [
                item.strip()
                for item in value.split(",")
                if item.strip()
            ]

        raise ValueError("Value must be a list or string.")

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_jwt_secret(
        cls,
        value: str,
    ) -> str:
        """Ensure JWT secret has sufficient length."""

        value = value.strip()

        if len(value) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be at least 32 characters long."
            )

        return value

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(
        cls,
        value: str,
    ) -> str:
        """Validate that the database is PostgreSQL."""

        value = value.strip()

        valid_prefixes = (
            "postgresql://",
            "postgresql+psycopg://",
            "postgresql+asyncpg://",
        )

        if not value.startswith(valid_prefixes):
            raise ValueError(
                "DATABASE_URL must be a valid PostgreSQL connection string."
            )

        return value

    @field_validator("MAX_PAGE_SIZE")
    @classmethod
    def validate_max_page_size(
        cls,
        value: int,
    ) -> int:
        """Ensure MAX_PAGE_SIZE is valid."""

        if value < 1:
            raise ValueError(
                "MAX_PAGE_SIZE must be greater than 0."
            )

        return value

    @field_validator("DEFAULT_PAGE_SIZE")
    @classmethod
    def validate_default_page_size(
        cls,
        value: int,
    ) -> int:
        """Ensure DEFAULT_PAGE_SIZE is positive."""

        if value < 1:
            raise ValueError(
                "DEFAULT_PAGE_SIZE must be greater than 0."
            )

        return value

    # -----------------------------------------------------------------------
    # Properties
    # -----------------------------------------------------------------------

    @property
    def is_production(self) -> bool:
        """Return True when running in production."""

        return self.ENVIRONMENT == "production"

    # -----------------------------------------------------------------------
    # Safe String / Representation
    # -----------------------------------------------------------------------

    def __repr__(self) -> str:
        """
        Prevent secrets from being exposed through repr() or logging.
        """

        return (
            f"Settings("
            f"environment={self.ENVIRONMENT!r}, "
            f"app_name={self.APP_NAME!r}"
            f")"
        )

    __str__ = __repr__


# ---------------------------------------------------------------------------
# Cached Settings
# ---------------------------------------------------------------------------

@lru_cache
def get_settings() -> Settings:
    """
    Create and cache application settings.

    The .env file is loaded only once per process.
    """

    return Settings()


# Global settings instance
settings = get_settings()