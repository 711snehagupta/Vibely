"""
backend/app/services/message_service.py

Async service layer for managing chat messages.

Responsibilities:
    - Create/send messages.
    - Fetch a single message.
    - Fetch paginated conversation messages.
    - Fetch the latest message.
    - Update text messages.
    - Delete messages.
    - Count messages in a conversation.

This module intentionally contains:
    - No FastAPI route definitions
    - No authentication/JWT logic
    - No Pydantic schema definitions
    - No Cloudinary/media upload logic

Routes should remain thin and call this service layer.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.conversation import Conversation
from app.model.conversation_member import ConversationMember
from app.model.message import Message
from app.model.user import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100

TEXT_MESSAGE_TYPE = "text"

VALID_MESSAGE_TYPES: frozenset[str] = frozenset(
    {
        "text",
        "image",
        "video",
        "file",
        "audio",
    }
)

MEDIA_MESSAGE_TYPES: frozenset[str] = frozenset(
    {
        "image",
        "video",
        "file",
        "audio",
    }
)


# ---------------------------------------------------------------------------
# Service exceptions
# ---------------------------------------------------------------------------


class MessageServiceError(Exception):
    """Base exception for all message-service failures."""


class MessageNotFoundError(MessageServiceError):
    """Raised when a requested message does not exist."""


class MessageAccessDeniedError(MessageServiceError):
    """Raised when a user is not authorized to access a message."""


class InvalidMessageTypeError(MessageServiceError):
    """Raised when an unsupported message type is provided."""


class EmptyMessageError(MessageServiceError):
    """Raised when a message has no valid content or media."""


class ConversationNotFoundError(MessageServiceError):
    """Raised when a referenced conversation does not exist."""


class ConversationAccessDeniedError(MessageServiceError):
    """Raised when a user is not a member of the conversation."""


class UserNotFoundError(MessageServiceError):
    """Raised when a referenced user does not exist or is inactive."""


# ---------------------------------------------------------------------------
# Internal validation helpers
# ---------------------------------------------------------------------------


def _validate_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    """
    Validate and normalize pagination parameters.

    Args:
        page: 1-indexed page number.
        page_size: Number of records per page.

    Returns:
        Validated (page, page_size).

    Raises:
        MessageServiceError:
            If page or page_size is less than 1.
    """
    if page < 1:
        raise MessageServiceError(
            "page must be >= 1."
        )

    if page_size < 1:
        raise MessageServiceError(
            "page_size must be >= 1."
        )

    page_size = min(page_size, MAX_PAGE_SIZE)

    return page, page_size


def _validate_message_type(
    message_type: str,
) -> str:
    """
    Validate and normalize the message type.

    Args:
        message_type: Message type provided by the caller.

    Returns:
        Normalized message type.

    Raises:
        InvalidMessageTypeError:
            If the type is unsupported.
    """
    if not isinstance(message_type, str):
        raise InvalidMessageTypeError(
            "message_type must be a string."
        )

    normalized_type = message_type.strip().lower()

    if normalized_type not in VALID_MESSAGE_TYPES:
        raise InvalidMessageTypeError(
            f"Unsupported message type: {message_type!r}. "
            f"Allowed types: {sorted(VALID_MESSAGE_TYPES)}."
        )

    return normalized_type


def _validate_message_content(
    message_type: str,
    content: str | None,
    media_url: str | None,
) -> tuple[str | None, str | None]:
    """
    Validate and normalize content/media_url.

    Rules:
        - text:
            content is required and non-empty.
        - image/video/file/audio:
            media_url is required.
            content is optional.
        - media URL and content are trimmed.
        - completely empty messages are rejected.

    Returns:
        Tuple of (normalized_content, normalized_media_url).

    Raises:
        EmptyMessageError:
            If required content/media is missing.
    """
    trimmed_content = (
        content.strip()
        if isinstance(content, str)
        else None
    )

    trimmed_media_url = (
        media_url.strip()
        if isinstance(media_url, str)
        else None
    )

    # Text messages require content.
    if message_type == TEXT_MESSAGE_TYPE:
        if not trimmed_content:
            raise EmptyMessageError(
                "Text messages require non-empty content."
            )

        # Text messages do not need media.
        return trimmed_content, None

    # Media messages require a media URL.
    if message_type in MEDIA_MESSAGE_TYPES:
        if not trimmed_media_url:
            raise EmptyMessageError(
                f"{message_type} messages require a media_url."
            )

        return trimmed_content, trimmed_media_url

    # Defensive fallback.
    raise InvalidMessageTypeError(
        f"Unsupported message type: {message_type!r}."
    )


# ---------------------------------------------------------------------------
# User helpers
# ---------------------------------------------------------------------------


async def _get_active_user_or_raise(
    db: AsyncSession,
    user_id: UUID,
) -> User:
    """
    Fetch an active user.

    Raises:
        UserNotFoundError:
            If user does not exist or is inactive.
    """
    result = await db.execute(
        select(User).where(
            User.id == user_id
        )
    )

    user = result.scalar_one_or_none()

    if user is None:
        logger.info(
            "Message user not found: user_id=%s",
            user_id,
        )
        raise UserNotFoundError(
            "User not found."
        )

    if not getattr(user, "is_active", True):
        logger.info(
            "Inactive user used for message operation: user_id=%s",
            user_id,
        )
        raise UserNotFoundError(
            "User is inactive."
        )

    return user


# ---------------------------------------------------------------------------
# Conversation helpers
# ---------------------------------------------------------------------------


async def _get_conversation_or_raise(
    db: AsyncSession,
    conversation_id: UUID,
) -> Conversation:
    """
    Fetch a conversation.

    Raises:
        ConversationNotFoundError:
            If the conversation does not exist.
    """
    result = await db.execute(
        select(Conversation).where(
            Conversation.id == conversation_id
        )
    )

    conversation = result.scalar_one_or_none()

    if conversation is None:
        logger.info(
            "Conversation not found: conversation_id=%s",
            conversation_id,
        )

        raise ConversationNotFoundError(
            "Conversation not found."
        )

    return conversation


async def _is_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> bool:
    """
    Efficiently check whether a user belongs to a conversation.
    """
    statement = select(
        exists().where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == user_id,
        )
    )

    result = await db.execute(statement)

    return bool(result.scalar())


async def _ensure_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> None:
    """
    Ensure the user belongs to the conversation.

    Raises:
        ConversationAccessDeniedError:
            If the user is not a member.
    """
    if not await _is_conversation_member(
        db=db,
        conversation_id=conversation_id,
        user_id=user_id,
    ):
        raise ConversationAccessDeniedError(
            "You must be a member of this conversation "
            "to perform this action."
        )


# ---------------------------------------------------------------------------
# Message helpers
# ---------------------------------------------------------------------------


async def _get_message_or_raise(
    db: AsyncSession,
    message_id: UUID,
) -> Message:
    """
    Fetch a message without eager-loading sender.

    Raises:
        MessageNotFoundError:
            If message does not exist.
    """
    result = await db.execute(
        select(Message).where(
            Message.id == message_id
        )
    )

    message = result.scalar_one_or_none()

    if message is None:
        logger.info(
            "Message not found: message_id=%s",
            message_id,
        )

        raise MessageNotFoundError(
            "Message not found."
        )

    return message


async def _get_message_with_sender(
    db: AsyncSession,
    message_id: UUID,
) -> Message:
    """
    Fetch a message with sender eagerly loaded.

    This prevents async lazy-loading / MissingGreenlet errors
    when the object is later serialized by Pydantic/FastAPI.
    """
    result = await db.execute(
        select(Message)
        .options(
            selectinload(Message.sender)
        )
        .where(
            Message.id == message_id
        )
    )

    message = result.scalar_one_or_none()

    if message is None:
        logger.info(
            "Message not found: message_id=%s",
            message_id,
        )

        raise MessageNotFoundError(
            "Message not found."
        )

    return message


# ---------------------------------------------------------------------------
# Create message
# ---------------------------------------------------------------------------


async def create_message(
    db: AsyncSession,
    conversation_id: UUID,
    sender_id: UUID,
    content: str | None = None,
    message_type: str = TEXT_MESSAGE_TYPE,
    media_url: str | None = None,
) -> Message:
    """
    Create/send a message inside a conversation.

    The sender must:
        1. Exist
        2. Be active
        3. Be a member of the conversation

    Args:
        db: Active async database session.
        conversation_id: Conversation UUID.
        sender_id: Authenticated sender UUID.
        content: Optional text content.
        message_type: text/image/video/file/audio.
        media_url: Optional media URL.

    Returns:
        Created Message with sender eagerly loaded.
    """
    try:
        # Validate conversation.
        await _get_conversation_or_raise(
            db=db,
            conversation_id=conversation_id,
        )

        # Validate sender.
        await _get_active_user_or_raise(
            db=db,
            user_id=sender_id,
        )

        # Only conversation members can send messages.
        await _ensure_conversation_member(
            db=db,
            conversation_id=conversation_id,
            user_id=sender_id,
        )

        # Validate message type/content.
        validated_type = _validate_message_type(
            message_type
        )

        final_content, final_media_url = (
            _validate_message_content(
                message_type=validated_type,
                content=content,
                media_url=media_url,
            )
        )

        message = Message(
            conversation_id=conversation_id,
            sender_id=sender_id,
            content=final_content,
            message_type=validated_type,
            media_url=final_media_url,
        )

        db.add(message)

        try:
            await db.commit()

        except IntegrityError as exc:
            await db.rollback()

            logger.exception(
                "Integrity error while creating message: "
                "conversation_id=%s sender_id=%s",
                conversation_id,
                sender_id,
            )

            raise MessageServiceError(
                "Could not send message due to a data integrity error."
            ) from exc

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while creating message: "
                "conversation_id=%s sender_id=%s",
                conversation_id,
                sender_id,
            )

            raise MessageServiceError(
                "Could not send message due to a database error."
            ) from exc

        # Re-fetch with sender eagerly loaded.
        created_message = await _get_message_with_sender(
            db=db,
            message_id=message.id,
        )

        logger.info(
            "Message created: message_id=%s conversation_id=%s "
            "sender_id=%s type=%s",
            created_message.id,
            conversation_id,
            sender_id,
            validated_type,
        )

        return created_message

    except (
        ConversationNotFoundError,
        UserNotFoundError,
        ConversationAccessDeniedError,
        InvalidMessageTypeError,
        EmptyMessageError,
        MessageServiceError,
    ):
        await db.rollback()
        raise


# ---------------------------------------------------------------------------
# Get single message
# ---------------------------------------------------------------------------


async def get_message_by_id(
    db: AsyncSession,
    message_id: UUID,
    user_id: UUID,
) -> Message:
    """
    Fetch a single message.

    The requesting user must be a member of the message's conversation.
    """
    try:
        # Fetch message.
        message = await _get_message_with_sender(
            db=db,
            message_id=message_id,
        )

        # Verify conversation membership.
        await _ensure_conversation_member(
            db=db,
            conversation_id=message.conversation_id,
            user_id=user_id,
        )

        return message

    except (
        MessageNotFoundError,
        ConversationAccessDeniedError,
    ):
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while fetching message: "
            "message_id=%s user_id=%s",
            message_id,
            user_id,
        )

        raise MessageServiceError(
            "Failed to fetch message due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get conversation messages
# ---------------------------------------------------------------------------


async def get_conversation_messages(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[Message], int]:
    """
    Fetch paginated messages for a conversation.

    Only conversation members can access the messages.

    Ordering:
        Newest first.

    Returns:
        (messages, total_count)
    """
    try:
        # Verify conversation exists.
        await _get_conversation_or_raise(
            db=db,
            conversation_id=conversation_id,
        )

        # Verify requester is a member.
        await _ensure_conversation_member(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        # Validate pagination.
        page, page_size = _validate_pagination(
            page=page,
            page_size=page_size,
        )

        offset = (page - 1) * page_size

        base_filter = (
            Message.conversation_id == conversation_id
        )

        # Count messages.
        count_result = await db.execute(
            select(func.count())
            .select_from(Message)
            .where(base_filter)
        )

        total_count = count_result.scalar_one()

        # Fetch current page.
        result = await db.execute(
            select(Message)
            .options(
                selectinload(Message.sender)
            )
            .where(base_filter)
            .order_by(
                Message.created_at.desc(),
                Message.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        messages = list(
            result.scalars().all()
        )

        return messages, total_count

    except (
        ConversationNotFoundError,
        ConversationAccessDeniedError,
        MessageServiceError,
    ):
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while listing conversation messages: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        raise MessageServiceError(
            "Failed to fetch conversation messages "
            "due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get latest message
# ---------------------------------------------------------------------------


async def get_latest_message(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> Message | None:
    """
    Fetch the latest message of a conversation.

    Returns:
        Latest Message or None when there are no messages.
    """
    try:
        # Verify conversation.
        await _get_conversation_or_raise(
            db=db,
            conversation_id=conversation_id,
        )

        # Verify requester membership.
        await _ensure_conversation_member(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        result = await db.execute(
            select(Message)
            .options(
                selectinload(Message.sender)
            )
            .where(
                Message.conversation_id == conversation_id
            )
            .order_by(
                Message.created_at.desc(),
                Message.id.desc(),
            )
            .limit(1)
        )

        return result.scalar_one_or_none()

    except (
        ConversationNotFoundError,
        ConversationAccessDeniedError,
        MessageServiceError,
    ):
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while fetching latest message: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        raise MessageServiceError(
            "Failed to fetch latest message "
            "due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Count messages
# ---------------------------------------------------------------------------


async def count_conversation_messages(
    db: AsyncSession,
    conversation_id: UUID,
) -> int:
    """
    Count messages in a conversation using SQL COUNT().
    """
    try:
        result = await db.execute(
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == conversation_id
            )
        )

        return result.scalar_one()

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while counting messages: "
            "conversation_id=%s",
            conversation_id,
        )

        raise MessageServiceError(
            "Failed to count conversation messages "
            "due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Update message
# ---------------------------------------------------------------------------


async def update_message(
    db: AsyncSession,
    message_id: UUID,
    user_id: UUID,
    content: str,
) -> Message:
    """
    Update a text message.

    Only the original sender can edit the message.

    Only text messages are editable.
    """
    try:
        # Fetch message.
        message = await _get_message_or_raise(
            db=db,
            message_id=message_id,
        )

        # Sender-only authorization.
        if message.sender_id != user_id:
            raise MessageAccessDeniedError(
                "You do not have permission to edit this message."
            )

        # Only text messages can be edited.
        if message.message_type != TEXT_MESSAGE_TYPE:
            raise InvalidMessageTypeError(
                "Only text messages can be edited."
            )

        # Validate content.
        if not isinstance(content, str):
            raise EmptyMessageError(
                "Message content must be a string."
            )

        trimmed_content = content.strip()

        if not trimmed_content:
            raise EmptyMessageError(
                "Message content cannot be empty."
            )

        message.content = trimmed_content
        message.updated_at = datetime.now(
            timezone.utc
        )

        try:
            await db.commit()

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while updating message: "
                "message_id=%s",
                message_id,
            )

            raise MessageServiceError(
                "Could not update message "
                "due to a database error."
            ) from exc

        # Re-fetch with sender eagerly loaded.
        updated_message = await _get_message_with_sender(
            db=db,
            message_id=message_id,
        )

        logger.info(
            "Message updated: message_id=%s user_id=%s",
            message_id,
            user_id,
        )

        return updated_message

    except (
        MessageNotFoundError,
        MessageAccessDeniedError,
        InvalidMessageTypeError,
        EmptyMessageError,
        MessageServiceError,
    ):
        await db.rollback()
        raise


# ---------------------------------------------------------------------------
# Delete message
# ---------------------------------------------------------------------------


async def delete_message(
    db: AsyncSession,
    message_id: UUID,
    user_id: UUID,
) -> None:
    """
    Permanently delete a message.

    Only the original sender may delete their own message.
    """
    try:
        # Fetch message.
        message = await _get_message_or_raise(
            db=db,
            message_id=message_id,
        )

        # Sender-only authorization.
        if message.sender_id != user_id:
            raise MessageAccessDeniedError(
                "You do not have permission to delete this message."
            )

        try:
            await db.delete(message)
            await db.commit()

        except IntegrityError as exc:
            await db.rollback()

            logger.exception(
                "Integrity error while deleting message: "
                "message_id=%s",
                message_id,
            )

            raise MessageServiceError(
                "Could not delete message "
                "due to a data integrity error."
            ) from exc

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while deleting message: "
                "message_id=%s",
                message_id,
            )

            raise MessageServiceError(
                "Could not delete message "
                "due to a database error."
            ) from exc

        logger.info(
            "Message deleted: message_id=%s user_id=%s",
            message_id,
            user_id,
        )

    except (
        MessageNotFoundError,
        MessageAccessDeniedError,
        MessageServiceError,
    ):
        await db.rollback()
        raise