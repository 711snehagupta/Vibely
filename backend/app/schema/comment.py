
"""
Vibely Backend - Comment Schemas

Pydantic v2 request/response schemas for post comments. Schemas only —
no SQLAlchemy models, database queries, routes, authentication, or
business logic.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


__all__ = [
    "CommentCreate",
    "CommentCreateRequest",
    "CommentUpdate",
    "CommentUpdateRequest",
    "CommentAuthorResponse",
    "CommentResponse",
    "CommentListResponse",
]


# ---------------------------------------------------------------------------
# Create Comment
# ---------------------------------------------------------------------------

class CommentCreateRequest(BaseModel):
    """
    Payload for creating a comment on a post.

    post_id identifies the target post.
    user_id always comes from the authenticated user.
    """

    model_config = ConfigDict(
        str_strip_whitespace=True
    )

    post_id: UUID

    content: str = Field(
        ...,
        min_length=1,
        max_length=1000,
    )


# ---------------------------------------------------------------------------
# Update Comment
# ---------------------------------------------------------------------------

class CommentUpdateRequest(BaseModel):
    """
    Payload for editing an existing comment's content.
    """

    model_config = ConfigDict(
        str_strip_whitespace=True
    )

    content: str = Field(
        ...,
        min_length=1,
        max_length=1000,
    )


# ---------------------------------------------------------------------------
# Comment Author
# ---------------------------------------------------------------------------

class CommentAuthorResponse(BaseModel):
    """
    Minimal public representation of a comment's author.
    """

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


# ---------------------------------------------------------------------------
# Comment Response
# ---------------------------------------------------------------------------

class CommentResponse(BaseModel):
    """
    Full representation of a single comment, including its author.
    """

    model_config = ConfigDict(
        from_attributes=True
    )

    id: UUID
    post_id: UUID
    user_id: UUID
    content: str
    created_at: datetime
    updated_at: datetime

    author: CommentAuthorResponse


# ---------------------------------------------------------------------------
# Comment List Response
# ---------------------------------------------------------------------------

class CommentListResponse(BaseModel):
    """
    Paginated response wrapper for returning multiple comments.
    """

    comments: list[CommentResponse]

    total: int = Field(
        ...,
        ge=0,
    )

    page: int = Field(
        ...,
        ge=1,
    )

    page_size: int = Field(
        ...,
        ge=1,
    )


# ---------------------------------------------------------------------------
# Backward-compatible aliases
# ---------------------------------------------------------------------------

CommentCreate = CommentCreateRequest
CommentUpdate = CommentUpdateRequest
