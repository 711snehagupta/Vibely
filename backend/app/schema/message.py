"""
Vibely Backend - Message Schemas

Pydantic v2 request/response schemas for chat messages. Schemas only —
no SQLAlchemy models, database queries, routes, authentication,
services, business logic, or WebSocket logic.

Matching ORM relationships expected on the SQLAlchemy side:
    Conversation.messages <-> Message.conversation
    User.messages         <-> Message.sender
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = [
    "MessageCreateRequest",
    "MessageUpdateRequest",
    "MessageSenderResponse",
    "MessageResponse",
    "MessageListResponse",
]

MessageType = Literal["text", "image", "video", "file", "audio"]


class MessageCreateRequest(BaseModel):
    """
    Payload for sending a message in a conversation. `conversation_id`
    comes from the API path and `sender_id` from the authenticated user
    — neither is accepted here, and `id`/`created_at`/`updated_at` are
    server-assigned. At least one of `content` or `media_url` must be
    present after whitespace is stripped, mirroring (at the request
    validation level, not as a database constraint) the app-level rule
    already enforced by the ORM model's CheckConstraint.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    content: str | None = Field(default=None, max_length=5000)
    message_type: MessageType
    media_url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_content_or_media_present(self) -> "MessageCreateRequest":
        """Rejects a message with neither non-empty content nor a non-empty media_url."""
        has_content = bool(self.content and self.content.strip())
        has_media = bool(self.media_url and self.media_url.strip())

        if not has_content and not has_media:
            raise ValueError("A message must include content, media, or both.")

        return self


class MessageUpdateRequest(BaseModel):
    """
    Payload for partially editing an existing message. Both fields are
    optional so a client can update only what changed. `id`,
    `conversation_id`, `sender_id`, `message_type`, `created_at`, and
    `updated_at` are intentionally absent — they must never be settable
    through this schema. An entirely empty request (both fields omitted)
    is not rejected here; whether that's a no-op is left to the service
    layer. If a field IS supplied, it may not resolve to an empty string
    after whitespace stripping.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    content: str | None = Field(default=None, max_length=5000)
    media_url: str | None = Field(default=None, max_length=500)

    @field_validator("content", "media_url", mode="after")
    @classmethod
    def reject_empty_if_provided(cls, value: str | None) -> str | None:
        """If a value is explicitly supplied, it must not be empty after stripping."""
        if value is not None and value == "":
            raise ValueError("Value cannot be empty if provided.")
        return value


class MessageSenderResponse(BaseModel):
    """Minimal public representation of a message's sender."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


class MessageResponse(BaseModel):
    """Full representation of a single message, including its sender, for API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    sender_id: UUID
    content: str | None = None
    message_type: MessageType
    media_url: str | None = None
    created_at: datetime
    updated_at: datetime
    sender: MessageSenderResponse


class MessageListResponse(BaseModel):
    """Paginated response wrapper for returning a conversation's messages."""

    messages: list[MessageResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)