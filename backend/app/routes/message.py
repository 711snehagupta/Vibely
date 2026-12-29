
from __future__ import annotations

"""
Vibely Backend - Message Routes

Thin FastAPI route layer for conversation messages.
Business logic is handled by app.services.message.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.message import Message
from app.model.user import User

from app.schema.message import (
    MessageCreateRequest,
    MessageListResponse,
    MessageResponse,
    MessageUpdateRequest,
)

from app.services import message as message_service

from app.services.message import (
    ConversationAccessDeniedError,
    ConversationNotFoundError,
    EmptyMessageError,
    InvalidMessageTypeError,
    MessageAccessDeniedError,
    MessageNotFoundError,
    MessageServiceError,
    UserNotFoundError,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# ROUTER
# ---------------------------------------------------------

router = APIRouter(
    prefix="/conversations/{conversation_id}/messages",
    tags=["Messages"],
)


# ---------------------------------------------------------
# HELPER: VERIFY MESSAGE BELONGS TO CONVERSATION
# ---------------------------------------------------------

async def _get_message_for_conversation(
    db: AsyncSession,
    conversation_id: UUID,
    message_id: UUID,
    user_id: UUID,
) -> Message:
    """
    Fetch a message and verify that it belongs to the
    conversation specified in the URL.
    """

    message = await message_service.get_message_by_id(
        db=db,
        message_id=message_id,
        user_id=user_id,
    )

    if message.conversation_id != conversation_id:
        raise MessageNotFoundError(
            "Message not found in this conversation."
        )

    return message


# ---------------------------------------------------------
# CREATE MESSAGE
# ---------------------------------------------------------

@router.post(
    "",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send a message",
)
async def create_message(
    conversation_id: UUID,
    data: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Message:

    try:
        return await message_service.create_message(
            db=db,
            conversation_id=conversation_id,
            sender_id=current_user.id,
            content=data.content,
            message_type=data.message_type,
            media_url=data.media_url,
        )

    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        ) from exc

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except InvalidMessageTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except EmptyMessageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except MessageServiceError as exc:
        logger.exception(
            "Failed to create message: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to send message.",
        ) from exc


# ---------------------------------------------------------
# GET CONVERSATION MESSAGES
# ---------------------------------------------------------

@router.get(
    "",
    response_model=MessageListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get conversation messages",
)
async def get_conversation_messages(
    conversation_id: UUID,
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        50,
        ge=1,
        le=100,
        description="Number of messages per page.",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageListResponse:

    try:
        messages, total = (
            await message_service.get_conversation_messages(
                db=db,
                conversation_id=conversation_id,
                user_id=current_user.id,
                page=page,
                page_size=page_size,
            )
        )

        return MessageListResponse(
            messages=messages,
            total=total,
            page=page,
            page_size=page_size,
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

    except MessageServiceError as exc:
        logger.exception(
            "Failed to fetch messages: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch messages.",
        ) from exc


# ---------------------------------------------------------
# GET LATEST MESSAGE
# IMPORTANT: Keep this before /{message_id}
# ---------------------------------------------------------

@router.get(
    "/latest",
    response_model=MessageResponse | None,
    status_code=status.HTTP_200_OK,
    summary="Get latest message",
)
async def get_latest_message(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Message | None:

    try:
        return await message_service.get_latest_message(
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

    except MessageServiceError as exc:
        logger.exception(
            "Failed to fetch latest message: conversation_id=%s",
            conversation_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch latest message.",
        ) from exc


# ---------------------------------------------------------
# GET MESSAGE BY ID
# ---------------------------------------------------------

@router.get(
    "/{message_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a message by ID",
)
async def get_message_by_id(
    conversation_id: UUID,
    message_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Message:

    try:
        return await _get_message_for_conversation(
            db=db,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=current_user.id,
        )

    except MessageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except MessageAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this message.",
        ) from exc

    except MessageServiceError as exc:
        logger.exception(
            "Failed to fetch message: message_id=%s",
            message_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch message.",
        ) from exc


# ---------------------------------------------------------
# UPDATE MESSAGE
# ---------------------------------------------------------

@router.patch(
    "/{message_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a message",
)
async def update_message(
    conversation_id: UUID,
    message_id: UUID,
    data: MessageUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Message:

    # Current service supports editing text content only.
    if data.content is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message content is required to update a text message.",
        )

    if data.media_url is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Updating message media is not supported.",
        )

    try:
        # Verify that the message belongs to the URL conversation.
        await _get_message_for_conversation(
            db=db,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=current_user.id,
        )

        return await message_service.update_message(
            db=db,
            message_id=message_id,
            user_id=current_user.id,
            content=data.content,
        )

    except MessageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        ) from exc

    except MessageAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to edit this message.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except InvalidMessageTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except EmptyMessageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except MessageServiceError as exc:
        logger.exception(
            "Failed to update message: message_id=%s",
            message_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update message.",
        ) from exc


# ---------------------------------------------------------
# DELETE MESSAGE
# ---------------------------------------------------------

@router.delete(
    "/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a message",
)
async def delete_message(
    conversation_id: UUID,
    message_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:

    try:
        # Verify that the message belongs to the URL conversation.
        await _get_message_for_conversation(
            db=db,
            conversation_id=conversation_id,
            message_id=message_id,
            user_id=current_user.id,
        )

        await message_service.delete_message(
            db=db,
            message_id=message_id,
            user_id=current_user.id,
        )

    except MessageNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found.",
        ) from exc

    except MessageAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this message.",
        ) from exc

    except ConversationAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a member of this conversation.",
        ) from exc

    except MessageServiceError as exc:
        logger.exception(
            "Failed to delete message: message_id=%s",
            message_id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete message.",
        ) from exc
