"""
Vibely Backend - Post Schemas

Pydantic v2 request/response schemas for posts. Schemas only — no
SQLAlchemy models, database queries, routes, authentication, or business
logic.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

# HttpUrl is imported for parity with the wider schema module conventions,
# but media_url intentionally stays a plain `str | None` (see PostBase)
# since the database column is String(500), not a URL type.


__all__ = [
    "PostBase",
    "CreatePostRequest",
    "UpdatePostRequest",
    "PostAuthorResponse",
    "PostResponse",
    "PostListResponse",
]


class PostBase(BaseModel):
    """
    Shared post content fields. Excludes `id`, `user_id`, `is_archived`,
    and timestamps — those are either server-assigned or context-specific
    and belong only in the request/response schemas that need them.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    caption: str | None = Field(default=None, max_length=2200)
    media_url: str | None = Field(default=None, max_length=500)
    media_type: str | None = Field(default=None, max_length=20)


class CreatePostRequest(BaseModel):
    """
    Payload for creating a new post. `user_id` is deliberately absent —
    the author is always derived from the authenticated request, never
    supplied by the client. At least one of `caption` or `media_url`
    must be present after whitespace is stripped.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    caption: str | None = Field(default=None, max_length=2200)
    media_url: str | None = Field(default=None, max_length=500)
    media_type: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def check_caption_or_media_present(self) -> "CreatePostRequest":
        """Rejects a post with neither a non-empty caption nor a non-empty media_url."""
        has_caption = bool(self.caption and self.caption.strip())
        has_media = bool(self.media_url and self.media_url.strip())

        if not has_caption and not has_media:
            raise ValueError("A post must include a caption, media, or both.")

        return self


class UpdatePostRequest(BaseModel):
    """
    Payload for partially updating an existing post. Every field is
    optional so the client can submit only what changed. `id`, `user_id`,
    `created_at`, and `updated_at` are intentionally absent — they must
    never be settable through this schema.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    caption: str | None = None
    media_url: str | None = None
    media_type: str | None = None
    is_archived: bool | None = None


class PostAuthorResponse(BaseModel):
    """Minimal public representation of a post's author, embedded in PostResponse."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class PostResponse(BaseModel):
    """Full representation of a single post, including its author, for API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    caption: str | None = None
    media_url: str | None = None
    media_type: str | None = None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    author: PostAuthorResponse


class PostListResponse(BaseModel):
    """Paginated response wrapper for returning multiple posts."""

    posts: list[PostResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)