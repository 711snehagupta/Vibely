"""
Vibely Backend - Conversation Member Schemas

Pydantic v2 request/response schemas for conversation membership.
Schemas only — no SQLAlchemy models, database queries, routes,
authentication, authorization, business logic, or WebSocket logic.
Uniqueness of (conversation_id, user_id) is enforced by the database's
UniqueConstraint, not duplicated here.
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "ConversationMemberCreateRequest",
    "ConversationMemberResponse",
    "ConversationMemberUserResponse",
    "ConversationMemberDetailResponse",
    "ConversationMemberListResponse",
]


class ConversationMemberCreateRequest(BaseModel):
    """
    Payload for adding a user to a conversation. Only `user_id` is
    accepted — the conversation is identified by the API path, so
    `conversation_id` is never supplied by the client here, and `id`/
    `joined_at` are server-assigned. Authorization (who may add members,
    and to which conversations) belongs to the service layer.
    """

    user_id: UUID


class ConversationMemberResponse(BaseModel):
    """Bare representation of a single membership record, without embedded user details."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    user_id: UUID
    joined_at: datetime


class ConversationMemberUserResponse(BaseModel):
    """Minimal public representation of a user who belongs to a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class ConversationMemberDetailResponse(BaseModel):
    """Membership record that also embeds the public profile of the member."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    user_id: UUID
    joined_at: datetime
    user: ConversationMemberUserResponse


class ConversationMemberListResponse(BaseModel):
    """Paginated response wrapper for returning a conversation's members."""

    members: list[ConversationMemberDetailResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)