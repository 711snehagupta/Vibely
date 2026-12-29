"""
Vibely Backend - Like Schemas

Pydantic v2 request/response schemas for post likes. Schemas only — no
SQLAlchemy models, database queries, routes, authentication, or business
logic. Duplicate-like prevention is enforced by the database's
UniqueConstraint(user_id, post_id) and the service layer, not here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "LikeCreateRequest",
    "LikeResponse",
    "LikeUserResponse",
    "LikeDetailResponse",
    "LikeListResponse",
]


class LikeCreateRequest(BaseModel):
    """
    Payload for liking a post. Only `post_id` is accepted — `user_id`
    always comes from the authenticated request, and `id`/`created_at`
    are server-assigned, so none of them appear here.
    """

    post_id: UUID


class LikeResponse(BaseModel):
    """Bare representation of a single like, without embedded user details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    post_id: UUID
    created_at: datetime


class LikeUserResponse(BaseModel):
    """Minimal public representation of the user who created a like."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class LikeDetailResponse(BaseModel):
    """Like representation that also embeds the public profile of the liking user."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    post_id: UUID
    created_at: datetime
    user: LikeUserResponse


class LikeListResponse(BaseModel):
    """Paginated response wrapper for returning the likes on a post."""

    likes: list[LikeDetailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)