"""
Vibely Backend - Conversation Schemas

Pydantic v2 request/response schemas for chat conversations.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


__all__ = [
    "ConversationCreateRequest",
    "ConversationUpdateRequest",
    "ConversationResponse",
    "ConversationMemberUserResponse",
    "ConversationMemberResponse",
    "ConversationDetailResponse",
    "ConversationListResponse",
]


# ---------------------------------------------------------
# CREATE CONVERSATION
# ---------------------------------------------------------

class ConversationCreateRequest(BaseModel):
    """Payload for creating a direct or group conversation."""

    model_config = ConfigDict(str_strip_whitespace=True)

    type: Literal["direct", "group"]

    # IDs of other participants. The logged-in user is added automatically.
    member_user_ids: list[UUID] = Field(..., min_length=1)

    name: str | None = Field(default=None, max_length=100)


# ---------------------------------------------------------
# UPDATE CONVERSATION
# ---------------------------------------------------------

class ConversationUpdateRequest(BaseModel):
    """Payload for updating a group conversation name."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, max_length=100)


# ---------------------------------------------------------
# BASIC CONVERSATION RESPONSE
# ---------------------------------------------------------


class ConversationResponse(BaseModel):
    """Basic representation of a conversation with unread count."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: str
    name: str | None = None
    created_at: datetime
    updated_at: datetime

    # Number of unread messages for the current user
    unread_count: int = Field(default=0, ge=0)



# ---------------------------------------------------------
# MEMBER USER RESPONSE
# ---------------------------------------------------------

class ConversationMemberUserResponse(BaseModel):
    """Public user information for a conversation member."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    full_name: str | None = None
    profile_picture: str | None = None
    is_verified: bool


# ---------------------------------------------------------
# CONVERSATION MEMBER RESPONSE
# ---------------------------------------------------------

class ConversationMemberResponse(BaseModel):
    """Information about a conversation member."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    user_id: UUID
    joined_at: datetime
    user: ConversationMemberUserResponse


# ---------------------------------------------------------
# CONVERSATION DETAIL RESPONSE
# ---------------------------------------------------------

class ConversationDetailResponse(BaseModel):
    """Conversation information including its members."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: str
    name: str | None = None
    created_at: datetime
    updated_at: datetime
    members: list[ConversationMemberResponse]


# ---------------------------------------------------------
# CONVERSATION LIST RESPONSE
# ---------------------------------------------------------

class ConversationListResponse(BaseModel):
    """Paginated list of conversations."""

    conversations: list[ConversationResponse]
    total: int = Field(..., ge=0)
    page: int = Field(..., ge=1)
    page_size: int = Field(..., ge=1)