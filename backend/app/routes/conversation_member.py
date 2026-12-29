from __future__ import annotations

"""
backend/app/routes/conversation_member.py

Thin FastAPI route layer for conversation-membership endpoints.

All business logic lives in `app.services.conversation_member`.

This module only:
    - declares routes and HTTP semantics,
    - resolves dependencies,
    - translates service exceptions into HTTP responses,
    - shapes request/response data.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.conversation_member import ConversationMember
from app.model.user import User
from app.schema.conversation_member import (
    ConversationMemberListResponse,
    ConversationMemberResponse,
)
from app.services import conversation_member as conversation_member_service
from app.services.conversation_member import (
    ConversationMemberAccessDeniedError,
    ConversationMemberAlreadyExistsError,
    ConversationMemberNotFoundError,
    ConversationMemberServiceError,
    CannotModifyDirectConversationError,
    ConversationNotFoundError,
    UserNotFoundError,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/conversations/{conversation_id}/members",
    tags=["Conversation Members"],
)


# --------------------------------------------------------------------------
# List members
# --------------------------------------------------------------------------

@router.get(
    "",
    response_model=ConversationMemberListResponse,
    status_code=status.HTTP_200_OK,
    summary="List conversation members",
)
async def get_conversation_members(
    conversation_id: UUID,
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page.",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationMemberListResponse:
    """Return a paginated list of conversation members."""

    try:
        members, total = await conversation_member_service.get_conversation_members(
            db,
            conversation_id,
            current_user.id,
            page=page,
            page_size=page_size,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to list conversation members: conversation_id=%s",
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch conversation members.",
        ) from exc

    return ConversationMemberListResponse(
        members=members,
        total=total,
        page=page,
        page_size=page_size,
    )


# --------------------------------------------------------------------------
# Add member
# --------------------------------------------------------------------------

@router.post(
    "",
    response_model=ConversationMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add member to conversation",
)
async def add_member(
    conversation_id: UUID,
    user_id: UUID = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationMember:
    """
    Add a user to a group conversation.

    Request body:
        {
            "user_id": "USER-UUID"
        }
    """

    try:
        return await conversation_member_service.add_member(
            db,
            conversation_id,
            current_user.id,
            user_id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to modify this conversation.",
        ) from exc

    except CannotModifyDirectConversationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Members cannot be added to a direct conversation.",
        ) from exc

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except ConversationMemberAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already a member of the conversation.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to add conversation member: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to add conversation member.",
        ) from exc


# --------------------------------------------------------------------------
# Get current user's membership
# --------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=ConversationMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user's membership",
)
async def get_my_membership(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationMember:

    try:
        return await conversation_member_service.get_conversation_member(
            db,
            conversation_id,
            current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to fetch membership: conversation_id=%s user_id=%s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch membership.",
        ) from exc


# --------------------------------------------------------------------------
# Membership status
# --------------------------------------------------------------------------

@router.get(
    "/status",
    status_code=status.HTTP_200_OK,
    summary="Check membership status",
)
async def get_my_membership_status(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, bool]:

    try:
        is_member = await conversation_member_service.is_conversation_member(
            db,
            conversation_id,
            current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to check membership status: conversation_id=%s user_id=%s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to check membership status.",
        ) from exc

    return {
        "is_member": is_member
    }


# --------------------------------------------------------------------------
# Get specific member
# --------------------------------------------------------------------------

@router.get(
    "/{user_id}",
    response_model=ConversationMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a specific conversation member",
)
async def get_conversation_member(
    conversation_id: UUID,
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationMember:

    try:
        return await conversation_member_service.get_conversation_member(
            db,
            conversation_id,
            user_id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationMemberNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to fetch member: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch member.",
        ) from exc


# --------------------------------------------------------------------------
# Remove member
# --------------------------------------------------------------------------

@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a conversation member",
)
async def remove_member(
    conversation_id: UUID,
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    try:
        await conversation_member_service.remove_member(
            db,
            conversation_id,
            current_user.id,
            user_id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to modify this conversation.",
        ) from exc

    except CannotModifyDirectConversationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Members cannot be removed from a direct conversation.",
        ) from exc

    except ConversationMemberNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to remove member: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to remove conversation member.",
        ) from exc


# --------------------------------------------------------------------------
# Leave conversation
# --------------------------------------------------------------------------

@router.post(
    "/leave",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave conversation",
)
async def leave_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    try:
        await conversation_member_service.leave_conversation(
            db,
            conversation_id,
            current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationMemberNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationMemberServiceError as exc:
        logger.exception(
            "Failed to leave conversation: conversation_id=%s user_id=%s",
            conversation_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to leave conversation.",
        ) from exc