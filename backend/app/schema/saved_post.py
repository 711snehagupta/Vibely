"""
Vibely Backend - Saved Post Schemas

Pydantic v2 request/response schemas for saving/unsaving posts. Schemas
only — no SQLAlchemy models, database queries, routes, authentication,
or business logic. Uniqueness of (user_id, post_id) is enforced by the
database's UniqueConstraint, not duplicated here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "SavedPostCreateRequest",
    "SavedPostResponse",
    "SavedPostUserResponse",
    "SavedPostDetailResponse",
    "SavedPostListResponse",
]


class SavedPostCreateRequest(BaseModel):
    """
    Payload for saving/bookmarking a post. Only `post_id` is accepted —
    `user_id` always comes from the authenticated request, and `id`/
    `created_at` are server-assigned, so none of them appear here.
    """

    post_id: UUID


class SavedPostResponse(BaseModel):
    """Bare representation of a single saved-post record, without embedded user details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    post_id: UUID
    created_at: datetime


class SavedPostUserResponse(BaseModel):
    """Minimal public representation of the user who saved a post."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class SavedPostDetailResponse(BaseModel):
    """Saved-post record that also embeds the public profile of the saving user."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    post_id: UUID
    created_at: datetime
    user: SavedPostUserResponse


class SavedPostListResponse(BaseModel):
    """Paginated response wrapper for the authenticated user's saved posts."""

    saved_posts: list[SavedPostDetailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)