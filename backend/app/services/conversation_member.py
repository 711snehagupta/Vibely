"""
backend/app/services/conversation_member_service.py

Async service layer for managing conversation memberships.

Responsibilities:
    - Fetch a single conversation member.
    - Fetch a paginated list of conversation members.
    - Add members to group conversations.
    - Remove members from group conversations.
    - Allow a member to leave a conversation.
    - Check membership existence.
    - Count conversation members.

This module intentionally contains:
    - No FastAPI routes
    - No authentication/JWT logic
    - No Pydantic schema definitions

Routes should remain thin and call this service layer.
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.conversation import Conversation
from app.model.conversation_member import ConversationMember
from app.model.user import User


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100

CONVERSATION_TYPE_DIRECT = "direct"
CONVERSATION_TYPE_GROUP = "group"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class ConversationMemberServiceError(Exception):
    """Base exception for conversation-member service errors."""


class ConversationMemberNotFoundError(ConversationMemberServiceError):
    """Raised when a requested membership does not exist."""


class ConversationMemberAccessDeniedError(ConversationMemberServiceError):
    """Raised when a user is not a member of the conversation."""


class ConversationMemberAlreadyExistsError(ConversationMemberServiceError):
    """Raised when adding a user who is already a member."""


class CannotRemoveLastMemberError(ConversationMemberServiceError):
    """Raised when removing a member would leave zero members."""


class CannotModifyDirectConversationError(ConversationMemberServiceError):
    """Raised when modifying membership of a direct conversation."""


class UserNotFoundError(ConversationMemberServiceError):
    """Raised when a referenced user does not exist or is inactive."""


class ConversationNotFoundError(ConversationMemberServiceError):
    """Raised when a referenced conversation does not exist."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _validate_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    """
    Validate and normalize pagination parameters.

    Args:
        page: 1-indexed page number.
        page_size: Number of items per page.

    Returns:
        Tuple of validated page and page_size.

    Raises:
        ConversationMemberServiceError:
            If page or page_size is less than 1.
    """
    if page < 1:
        raise ConversationMemberServiceError(
            "page must be >= 1."
        )

    if page_size < 1:
        raise ConversationMemberServiceError(
            "page_size must be >= 1."
        )

    page_size = min(page_size, MAX_PAGE_SIZE)

    return page, page_size


async def _get_active_user_or_raise(
    db: AsyncSession,
    user_id: UUID,
) -> User:
    """
    Fetch a user by ID and require the user to be active.

    Raises:
        UserNotFoundError:
            If the user does not exist or is inactive.
    """
    result = await db.execute(
        select(User).where(User.id == user_id)
    )

    user = result.scalar_one_or_none()

    if user is None:
        logger.info(
            "User not found: user_id=%s",
            user_id,
        )
        raise UserNotFoundError(
            f"User {user_id} not found."
        )

    if not getattr(user, "is_active", True):
        logger.info(
            "Inactive user attempted conversation membership operation: "
            "user_id=%s",
            user_id,
        )
        raise UserNotFoundError(
            f"User {user_id} is inactive."
        )

    return user


async def _get_conversation_or_raise(
    db: AsyncSession,
    conversation_id: UUID,
) -> Conversation:
    """
    Fetch a conversation by ID.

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
            f"Conversation {conversation_id} not found."
        )

    return conversation


async def _get_membership(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> ConversationMember | None:
    """
    Fetch a membership without loading the user relationship.
    """
    result = await db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == user_id,
        )
    )

    return result.scalar_one_or_none()


async def _get_membership_or_raise(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> ConversationMember:
    """
    Fetch a membership and raise when it does not exist.
    """
    membership = await _get_membership(
        db=db,
        conversation_id=conversation_id,
        user_id=user_id,
    )

    if membership is None:
        raise ConversationMemberNotFoundError(
            "Conversation membership not found."
        )

    return membership


async def _get_conversation_type(
    db: AsyncSession,
    conversation_id: UUID,
) -> str:
    """
    Fetch only the conversation type.
    """
    result = await db.execute(
        select(Conversation.type).where(
            Conversation.id == conversation_id
        )
    )

    conversation_type = result.scalar_one_or_none()

    if conversation_type is None:
        raise ConversationNotFoundError(
            f"Conversation {conversation_id} not found."
        )

    return conversation_type


def _ensure_group_conversation(
    conversation_type: str,
) -> None:
    """
    Ensure a membership-modifying operation targets a group conversation.

    Raises:
        CannotModifyDirectConversationError:
            If the conversation is direct.
    """
    if conversation_type != CONVERSATION_TYPE_GROUP:
        raise CannotModifyDirectConversationError(
            "Members cannot be added to or removed from a direct conversation."
        )


async def _require_membership(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> None:
    """
    Ensure the specified user belongs to the conversation.
    """
    is_member = await is_conversation_member(
        db=db,
        conversation_id=conversation_id,
        user_id=user_id,
    )

    if not is_member:
        raise ConversationMemberAccessDeniedError(
            "You must be a member of this conversation "
            "to perform this action."
        )


# ---------------------------------------------------------------------------
# Read operations
# ---------------------------------------------------------------------------


async def get_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> ConversationMember:
    """
    Get one conversation membership with its user eagerly loaded.

    Args:
        db: Active async database session.
        conversation_id: Conversation UUID.
        user_id: User UUID.

    Returns:
        ConversationMember with User relationship loaded.

    Raises:
        ConversationMemberNotFoundError:
            If the membership does not exist.
        ConversationMemberServiceError:
            On database failure.
    """
    try:
        result = await db.execute(
            select(ConversationMember)
            .options(
                selectinload(ConversationMember.user)
            )
            .where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user_id,
            )
        )

        membership = result.scalar_one_or_none()

        if membership is None:
            raise ConversationMemberNotFoundError(
                "Conversation membership not found."
            )

        return membership

    except ConversationMemberNotFoundError:
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while fetching conversation member: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        raise ConversationMemberServiceError(
            "Failed to fetch conversation member "
            "due to a database error."
        ) from exc


async def get_conversation_members(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[ConversationMember], int]:
    """
    Get a paginated list of members in a conversation.

    Only current members of the conversation can view its members.

    Returns:
        (members, total_count)
    """
    try:
        await _get_conversation_or_raise(
            db=db,
            conversation_id=conversation_id,
        )

        await _require_membership(
            db=db,
            conversation_id=conversation_id,
            user_id=requester_user_id,
        )

        page, page_size = _validate_pagination(
            page=page,
            page_size=page_size,
        )

        offset = (page - 1) * page_size

        base_filter = (
            ConversationMember.conversation_id == conversation_id
        )

        count_result = await db.execute(
            select(func.count())
            .select_from(ConversationMember)
            .where(base_filter)
        )

        total_count = count_result.scalar_one()

        result = await db.execute(
            select(ConversationMember)
            .options(
                selectinload(ConversationMember.user)
            )
            .where(base_filter)
            .order_by(
                ConversationMember.joined_at.asc(),
                ConversationMember.user_id.asc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        members = list(
            result.scalars().all()
        )

        return members, total_count

    except (
        ConversationNotFoundError,
        ConversationMemberAccessDeniedError,
        ConversationMemberServiceError,
    ):
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while listing conversation members: "
            "conversation_id=%s requester_user_id=%s",
            conversation_id,
            requester_user_id,
        )

        raise ConversationMemberServiceError(
            "Failed to fetch conversation members "
            "due to a database error."
        ) from exc


async def is_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> bool:
    """
    Check whether a user belongs to a conversation.

    Uses an EXISTS query without loading the membership row.
    """
    try:
        statement = select(
            exists().where(
                ConversationMember.conversation_id == conversation_id,
                ConversationMember.user_id == user_id,
            )
        )

        result = await db.execute(statement)

        return bool(result.scalar())

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while checking conversation membership: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        raise ConversationMemberServiceError(
            "Failed to check conversation membership."
        ) from exc


async def count_conversation_members(
    db: AsyncSession,
    conversation_id: UUID,
) -> int:
    """
    Return the number of members in a conversation.
    """
    try:
        result = await db.execute(
            select(func.count())
            .select_from(ConversationMember)
            .where(
                ConversationMember.conversation_id == conversation_id
            )
        )

        return result.scalar_one()

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while counting conversation members: "
            "conversation_id=%s",
            conversation_id,
        )

        raise ConversationMemberServiceError(
            "Failed to count conversation members."
        ) from exc


# ---------------------------------------------------------------------------
# Add member
# ---------------------------------------------------------------------------


async def add_member(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    user_id: UUID,
) -> ConversationMember:
    """
    Add a user to a group conversation.

    The requester must already belong to the conversation.
    """
    try:
        # Validate requester.
        await _get_active_user_or_raise(
            db=db,
            user_id=requester_user_id,
        )

        # Validate target user.
        await _get_active_user_or_raise(
            db=db,
            user_id=user_id,
        )

        # Verify conversation exists and get its type.
        conversation_type = await _get_conversation_type(
            db=db,
            conversation_id=conversation_id,
        )

        # Requester must be a member.
        await _require_membership(
            db=db,
            conversation_id=conversation_id,
            user_id=requester_user_id,
        )

        # Direct chats cannot receive additional members.
        _ensure_group_conversation(
            conversation_type
        )

        # Prevent duplicate membership.
        if await is_conversation_member(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        ):
            raise ConversationMemberAlreadyExistsError(
                "This user is already a member of the conversation."
            )

        membership = ConversationMember(
            conversation_id=conversation_id,
            user_id=user_id,
        )

        db.add(membership)

        try:
            await db.commit()

        except IntegrityError as exc:
            await db.rollback()

            logger.warning(
                "Duplicate membership race detected: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )

            raise ConversationMemberAlreadyExistsError(
                "This user is already a member of the conversation."
            ) from exc

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while adding member: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )

            raise ConversationMemberServiceError(
                "Failed to add conversation member "
                "due to a database error."
            ) from exc

        # Refresh generated values.
        await db.refresh(membership)

        # Eager-load user relationship before returning.
        result = await db.execute(
            select(ConversationMember)
            .options(
                selectinload(ConversationMember.user)
            )
            .where(
                ConversationMember.id == membership.id
            )
        )

        created_membership = result.scalar_one()

        logger.info(
            "Conversation member added: "
            "conversation_id=%s user_id=%s requester_user_id=%s",
            conversation_id,
            user_id,
            requester_user_id,
        )

        return created_membership

    except (
        ConversationNotFoundError,
        ConversationMemberAccessDeniedError,
        ConversationMemberAlreadyExistsError,
        CannotModifyDirectConversationError,
        UserNotFoundError,
        ConversationMemberServiceError,
    ):
        raise


# ---------------------------------------------------------------------------
# Remove member
# ---------------------------------------------------------------------------


async def remove_member(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    user_id: UUID,
) -> None:
    """
    Remove a user from a group conversation.

    The requester must already belong to the conversation.
    """
    try:
        # Ensure conversation exists.
        conversation_type = await _get_conversation_type(
            db=db,
            conversation_id=conversation_id,
        )

        # Requester must be a member.
        await _require_membership(
            db=db,
            conversation_id=conversation_id,
            user_id=requester_user_id,
        )

        # Direct conversations cannot have members removed.
        _ensure_group_conversation(
            conversation_type
        )

        # Target membership must exist.
        membership = await _get_membership_or_raise(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        # Check remaining member count.
        member_count = await count_conversation_members(
            db=db,
            conversation_id=conversation_id,
        )

        if member_count <= 1:
            raise CannotRemoveLastMemberError(
                "Cannot remove the last remaining member."
            )

        await db.delete(membership)

        try:
            await db.commit()

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while removing member: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )

            raise ConversationMemberServiceError(
                "Failed to remove conversation member "
                "due to a database error."
            ) from exc

        logger.info(
            "Conversation member removed: "
            "conversation_id=%s user_id=%s requester_user_id=%s",
            conversation_id,
            user_id,
            requester_user_id,
        )

    except (
        ConversationNotFoundError,
        ConversationMemberAccessDeniedError,
        ConversationMemberNotFoundError,
        CannotModifyDirectConversationError,
        CannotRemoveLastMemberError,
        ConversationMemberServiceError,
    ):
        raise


# ---------------------------------------------------------------------------
# Leave conversation
# ---------------------------------------------------------------------------


async def leave_conversation(
    db: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
) -> None:
    """
    Remove the caller's own membership from a conversation.

    Works for both direct and group conversations.

    The caller can only remove their own membership.
    """
    try:
        # Ensure conversation exists.
        await _get_conversation_or_raise(
            db=db,
            conversation_id=conversation_id,
        )

        # Get caller's own membership.
        membership = await _get_membership_or_raise(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        await db.delete(membership)

        try:
            await db.commit()

        except SQLAlchemyError as exc:
            await db.rollback()

            logger.exception(
                "Database error while leaving conversation: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )

            raise ConversationMemberServiceError(
                "Failed to leave conversation "
                "due to a database error."
            ) from exc

        logger.info(
            "User left conversation: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    except (
        ConversationNotFoundError,
        ConversationMemberNotFoundError,
        ConversationMemberServiceError,
    ):
        raise