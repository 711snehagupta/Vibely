"""
Vibely Backend - User Schemas

Pydantic v2 request/response schemas for user profile and public user
data. Schemas only — no SQLAlchemy models, database queries, routes, or
business logic. Authentication schemas (RegisterRequest, LoginRequest,
TokenResponse, ForgotPasswordRequest, ResetPasswordRequest) live in
app/schema/auth.py and are not duplicated here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

__all__ = [
    "UserBase",
    "UserResponse",
    "UserPublicResponse",
    "UserUpdateRequest",
    "UserListResponse",
]


class UserBase(BaseModel):
    """
    Shared profile fields common to user-facing schemas. Deliberately
    excludes `password_hash` and any other sensitive/internal field —
    this class is never used to accept or expose credentials.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(..., min_length=3, max_length=30)
    full_name: str | None = Field(default=None, max_length=100)
    bio: str | None = Field(default=None, max_length=500)
    profile_picture: str | None = Field(default=None, max_length=500)


class UserResponse(BaseModel):
    """
    Full user representation returned to the authenticated user
    themselves (e.g. `GET /auth/me`). Includes `email` but never
    `password_hash`. Built directly from the SQLAlchemy `User` model via
    `from_attributes`.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: EmailStr
    full_name: str | None = None
    bio: str | None = None
    profile_picture: str | None = None
    is_verified: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserPublicResponse(BaseModel):
    """
    Public-facing representation of another user's profile (e.g. viewing
    someone else's profile page, search results, follower lists). Omits
    `email`, `is_active`, `updated_at`, and any other field that isn't
    meant to be visible to other users.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    bio: str | None = None
    profile_picture: str | None = None
    is_verified: bool
    created_at: datetime


class UserUpdateRequest(BaseModel):
    """
    Payload for the authenticated user updating their own profile. Every
    field is optional so a client can submit only the fields it wants to
    change (a partial update). Fields such as `id`, `email`,
    `password_hash`, `is_verified`, `is_active`, `created_at`, and
    `updated_at` are intentionally absent — they must never be settable
    through this schema.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    username: str | None = Field(default=None, min_length=3, max_length=30)
    full_name: str | None = Field(default=None, max_length=100)
    bio: str | None = Field(default=None, max_length=500)
    profile_picture: str | None = Field(default=None, max_length=500)


class UserListResponse(BaseModel):
    """Paginated/bulk response wrapper for returning multiple public user profiles."""

    users: list[UserPublicResponse]
    total: int = Field(..., ge=0)