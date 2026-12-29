from __future__ import annotations

"""
Vibely Backend - Conversation Routes

Thin FastAPI route layer for conversation endpoints.
All business logic is handled by app.services.conversation_service.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.conversation import Conversation
from app.model.user import User
from app.services import conversation as conversation_service

from app.schema.conversation import (
    ConversationCreateRequest,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdateRequest,
)

from app.services import conversation as conversation_service

from app.services.conversation import (
    ConversationAccessDeniedError,
    ConversationAlreadyExistsError,
    ConversationNotFoundError,
    ConversationServiceError,
    InvalidConversationTypeError,
    UserNotFoundError,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# ROUTER
# ---------------------------------------------------------

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


# ---------------------------------------------------------
# CREATE CONVERSATION
# ---------------------------------------------------------

@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a direct or group conversation",
)
async def create_conversation(
    data: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Conversation:

    try:
        return await conversation_service.create_conversation(
            db=db,
            creator_user_id=current_user.id,
            conversation_type=data.type,
            member_user_ids=data.member_user_ids,
            name=data.name,
        )

    except InvalidConversationTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except ConversationAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A direct conversation between these users already exists.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to create conversation: creator_user_id=%s",
            current_user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create conversation.",
        ) from exc


# ---------------------------------------------------------
# GET MY CONVERSATIONS
# ---------------------------------------------------------

@router.get(
    "/me",
    response_model=ConversationListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated user's conversations",
)
async def get_my_conversations(
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page (maximum 100).",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationListResponse:

    try:
        conversations, total = (
            await conversation_service.get_user_conversations(
                db=db,
                user_id=current_user.id,
                page=page,
                page_size=page_size,
            )
        )

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to fetch conversations: user_id=%s",
            current_user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch conversations.",
        ) from exc

    return ConversationListResponse(
        conversations=conversations,
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------
# GET SINGLE CONVERSATION
# ---------------------------------------------------------

@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a conversation by ID",
)
async def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Conversation:

    try:
        return await conversation_service.get_conversation_by_id(
            db=db,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to fetch conversation: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch conversation.",
        ) from exc


# ---------------------------------------------------------
# UPDATE CONVERSATION NAME
# ---------------------------------------------------------

@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a group conversation name",
)
async def update_conversation_name(
    conversation_id: UUID,
    data: ConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Conversation:

    try:
        return await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_id,
            requester_user_id=current_user.id,
            name=data.name,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to update conversation: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------
# LEAVE CONVERSATION
# ---------------------------------------------------------

@router.post(
    "/{conversation_id}/leave",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Leave a conversation",
)
async def leave_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    try:
        await conversation_service.leave_conversation(
            db=db,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to leave conversation: conversation_id=%s user_id=%s",
            conversation_id,
            current_user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to leave conversation.",
        ) from exc


# ---------------------------------------------------------
# DELETE CONVERSATION
# ---------------------------------------------------------

@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation",
)
async def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    try:
        await conversation_service.delete_conversation(
            db=db,
            conversation_id=conversation_id,
            requester_user_id=current_user.id,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to delete conversation: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete conversation.",
        ) from exc
        
# ---------------------------------------------------------
# MARK CONVERSATION AS READ
# ---------------------------------------------------------

@router.post(
    "/{conversation_id}/read",
    status_code=status.HTTP_200_OK,
    summary="Mark conversation messages as read",
)
async def mark_conversation_read(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        await conversation_service.mark_conversation_read(
            db=db,
            conversation_id=conversation_id,
            user_id=current_user.id,
        )

        return {
            "success": True,
            "message": "Conversation marked as read.",
        }

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except ConversationServiceError as exc:
        logger.exception(
            "Failed to mark conversation as read: conversation_id=%s",
            conversation_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to mark conversation as read.",
        ) from exc