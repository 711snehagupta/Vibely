"""
Vibely Backend - Follow Schemas

Pydantic v2 request/response schemas for follow/follower relationships.
Schemas only — no SQLAlchemy models, database queries, routes,
authentication, or business logic. Uniqueness and no-self-follow rules
are enforced by the database's UniqueConstraint and CheckConstraint, not
duplicated here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "FollowCreateRequest",
    "FollowResponse",
    "FollowUserResponse",
    "FollowDetailResponse",
    "FollowerDetailResponse",
    "FollowListResponse",
    "FollowerListResponse",
]


class FollowCreateRequest(BaseModel):
    """
    Payload for following another user. Only `following_id` is accepted —
    the authenticated user is always the follower, so `follower_id` is
    never supplied by the client. `id` and `created_at` are
    server-assigned and also absent here.
    """

    following_id: UUID


class FollowResponse(BaseModel):
    """Bare representation of a single follow relationship, without embedded user details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    follower_id: UUID
    following_id: UUID
    created_at: datetime


class FollowUserResponse(BaseModel):
    """Minimal public representation of a user, used in follower/following lists."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class FollowDetailResponse(BaseModel):
    """Follow relationship that also embeds the public profile of the user being followed."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    follower_id: UUID
    following_id: UUID
    created_at: datetime
    following: FollowUserResponse


class FollowerDetailResponse(BaseModel):
    """Follow relationship that also embeds the public profile of the follower."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    follower_id: UUID
    following_id: UUID
    created_at: datetime
    follower: FollowUserResponse


class FollowListResponse(BaseModel):
    """Paginated response wrapper for the users a given user is following."""

    following: list[FollowDetailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)


class FollowerListResponse(BaseModel):
    """Paginated response wrapper for the users following a given user."""

    followers: list[FollowerDetailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)