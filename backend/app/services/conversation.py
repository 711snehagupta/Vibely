"""
backend/app/services/conversation_service.py

Async service layer for managing conversations (direct and group chats)
and their memberships.

Responsibilities:
    - Create direct or group conversations, with membership validation.
    - Fetch a single conversation, scoped to members only.
    - Fetch a paginated list of a user's conversations.
    - Add / remove members of group conversations.
    - Update a group conversation's name.
    - Allow a member to leave a conversation.
    - Delete a conversation (member-authorized).

This module intentionally contains no FastAPI route definitions, no
authentication logic, and no Pydantic schema definitions. It only deals
with persistence concerns around the `Conversation` and `ConversationMember`
models.

Assumptions about the existing models (per project spec):
    - `Conversation.type` stores the conversation type ("direct" | "group").
    - `Conversation.name` is nullable and only meaningful for group chats.
    - `Conversation.members` relates to `ConversationMember`.
    - `Conversation.messages` relates to `Message` (cascade-configured on
      the model; this service relies on that cascade for deletes).
    - `ConversationMember.conversation` / `ConversationMember.user` are the
      relationships back to `Conversation` / `User`.
    - `ConversationMember` has a UniqueConstraint on
      (conversation_id, user_id).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.model.conversation import Conversation
from app.model.conversation_member import ConversationMember
from app.model.message import Message
from app.model.user import User

logger = logging.getLogger(__name__)

VALID_CONVERSATION_TYPES: frozenset[str] = frozenset({"direct", "group"})
MAX_PAGE_SIZE = 100


class ConversationServiceError(Exception):
    """Base exception for all conversation-service related errors."""


class ConversationNotFoundError(ConversationServiceError):
    """Raised when an expected conversation does not exist."""


class ConversationAccessDeniedError(ConversationServiceError):
    """Raised when a user attempts to access a conversation they are not a member of."""


class ConversationAlreadyExistsError(ConversationServiceError):
    """Raised when attempting to create a duplicate direct conversation."""


class InvalidConversationTypeError(ConversationServiceError):
    """Raised when an unsupported conversation_type is supplied."""


class UserNotFoundError(ConversationServiceError):
    """Raised when a referenced user does not exist or is not active."""


# --------------------------------------------------------------------------
# Internal helpers
# --------------------------------------------------------------------------


def _validate_pagination(page: int, page_size: int) -> tuple[int, int]:
    """
    Validate and normalize pagination parameters.

    Args:
        page: 1-indexed page number.
        page_size: Number of items per page.

    Returns:
        A tuple of (page, page_size) normalized to valid bounds.

    Raises:
        ConversationServiceError: If page < 1 or page_size < 1.
    """
    if page < 1:
        raise ConversationServiceError("page must be >= 1.")
    if page_size < 1:
        raise ConversationServiceError("page_size must be >= 1.")
    if page_size > MAX_PAGE_SIZE:
        page_size = MAX_PAGE_SIZE
    return page, page_size


def _validate_conversation_type(conversation_type: str) -> None:
    """
    Validate that a conversation type is supported.

    Args:
        conversation_type: The type string to validate.

    Raises:
        InvalidConversationTypeError: If the type is not "direct" or "group".
    """
    if conversation_type not in VALID_CONVERSATION_TYPES:
        raise InvalidConversationTypeError(
            f"Invalid conversation_type '{conversation_type}'. "
            f"Allowed types: {sorted(VALID_CONVERSATION_TYPES)}."
        )


async def _get_active_user_or_raise(db: AsyncSession, user_id: UUID) -> User:
    """
    Fetch a user by id, ensuring it exists and is active.

    Args:
        db: Active async database session.
        user_id: Identifier of the user to look up.

    Returns:
        The matching `User` instance.

    Raises:
        UserNotFoundError: If the user does not exist or is not active.
    """
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        logger.info("User lookup failed: user_id=%s does not exist", user_id)
        raise UserNotFoundError(f"User {user_id} does not exist.")

    if not getattr(user, "is_active", True):
        logger.info("User lookup failed: user_id=%s is not active", user_id)
        raise UserNotFoundError(f"User {user_id} is not active.")

    return user


async def _get_conversation_or_raise(
    db: AsyncSession, conversation_id: UUID
) -> Conversation:
    """
    Fetch a bare conversation by id (no eager loading).

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.

    Returns:
        The matching `Conversation` instance.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
    """
    result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        logger.info(
            "Conversation lookup failed: conversation_id=%s does not exist",
            conversation_id,
        )
        raise ConversationNotFoundError(
            f"Conversation {conversation_id} does not exist."
        )

    return conversation


async def _get_membership(
    db: AsyncSession, conversation_id: UUID, user_id: UUID
) -> ConversationMember | None:
    """
    Fetch a conversation membership record, if it exists.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        user_id: Identifier of the user.

    Returns:
        The matching `ConversationMember`, or `None` if not found.
    """
    result = await db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()


async def _get_membership_or_raise(
    db: AsyncSession, conversation_id: UUID, user_id: UUID
) -> ConversationMember:
    """
    Fetch a conversation membership record, raising if the user is not a member.

    Assumes the conversation's existence has already been verified by the
    caller; this only checks membership.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        user_id: Identifier of the user.

    Returns:
        The matching `ConversationMember`.

    Raises:
        ConversationAccessDeniedError: If the user is not a member.
    """
    membership = await _get_membership(db, conversation_id, user_id)

    if membership is None:
        logger.info(
            "Access denied: user_id=%s is not a member of conversation_id=%s",
            user_id,
            conversation_id,
        )
        raise ConversationAccessDeniedError(
            f"User {user_id} is not a member of conversation {conversation_id}."
        )

    return membership


async def _get_conversation_with_members(
    db: AsyncSession, conversation_id: UUID
) -> Conversation:
    """
    Fetch a conversation with its members and each member's user eagerly loaded.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.

    Returns:
        The matching `Conversation` instance.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
    """
    result = await db.execute(
        select(Conversation)
        .options(
            selectinload(Conversation.members).selectinload(ConversationMember.user)
        )
        .where(Conversation.id == conversation_id)
    )
    conversation = result.scalar_one_or_none()

    if conversation is None:
        logger.info(
            "Conversation lookup failed: conversation_id=%s does not exist",
            conversation_id,
        )
        raise ConversationNotFoundError(
            f"Conversation {conversation_id} does not exist."
        )

    return conversation


async def _conversation_exists_between_users(
    db: AsyncSession, user_id_a: UUID, user_id_b: UUID
) -> Conversation | None:
    """
    Find an existing direct conversation between exactly two given users.

    Used to prevent duplicate direct conversations between the same pair
    of users.

    Args:
        db: Active async database session.
        user_id_a: Identifier of the first user.
        user_id_b: Identifier of the second user.

    Returns:
        The existing direct `Conversation` between the two users, with
        members/users eagerly loaded, or `None` if none exists.
    """
    cm_a = aliased(ConversationMember)
    cm_b = aliased(ConversationMember)

    # Conversations that have exactly 2 members.
    two_member_conversation_ids = (
        select(ConversationMember.conversation_id)
        .group_by(ConversationMember.conversation_id)
        .having(func.count(ConversationMember.user_id) == 2)
    )

    stmt = (
        select(Conversation)
        .join(cm_a, cm_a.conversation_id == Conversation.id)
        .join(cm_b, cm_b.conversation_id == Conversation.id)
        .where(
            Conversation.type == "direct",
            cm_a.user_id == user_id_a,
            cm_b.user_id == user_id_b,
            Conversation.id.in_(two_member_conversation_ids),
        )
        .options(
            selectinload(Conversation.members).selectinload(ConversationMember.user)
        )
    )
    result = await db.execute(stmt)
    return result.scalars().first()


# --------------------------------------------------------------------------
# Public service functions
# --------------------------------------------------------------------------


async def create_conversation(
    db: AsyncSession,
    creator_user_id: UUID,
    conversation_type: str,
    member_user_ids: list[UUID],
    name: str | None = None,
) -> Conversation:
    """
    Create a direct or group conversation.

    The creator is always included as a member even if not present in
    `member_user_ids`. Duplicate member ids are removed.

    Args:
        db: Active async database session.
        creator_user_id: Identifier of the user creating the conversation.
        conversation_type: Either "direct" or "group".
        member_user_ids: Identifiers of the users to include as members
            (in addition to the creator).
        name: Optional display name. Only meaningful for group conversations;
            ignored (stored as None) for direct conversations.

    Returns:
        The newly created `Conversation`, with members/users eagerly loaded.

    Raises:
        InvalidConversationTypeError: If conversation_type is invalid.
        UserNotFoundError: If the creator or any member does not exist or
            is inactive.
        ConversationServiceError: If member-count constraints are violated,
            or for any unexpected database error.
        ConversationAlreadyExistsError: If a direct conversation already
            exists between the two users.
    """
    _validate_conversation_type(conversation_type)

    try:
        await _get_active_user_or_raise(db, creator_user_id)

        unique_member_ids: set[UUID] = set(member_user_ids)
        unique_member_ids.add(creator_user_id)

        for uid in unique_member_ids:
            if uid != creator_user_id:
                await _get_active_user_or_raise(db, uid)

        if conversation_type == "direct":
            if len(unique_member_ids) != 2:
                raise ConversationServiceError(
                    "A direct conversation must contain exactly 2 unique users."
                )
            other_user_id = next(
                uid for uid in unique_member_ids if uid != creator_user_id
            )
            existing = await _conversation_exists_between_users(
                db, creator_user_id, other_user_id
            )
            if existing is not None:
                logger.info(
                    "Duplicate direct conversation attempt: user_a=%s user_b=%s",
                    creator_user_id,
                    other_user_id,
                )
                raise ConversationAlreadyExistsError(
                    "A direct conversation between these users already exists."
                )
            resolved_name: str | None = None
        else:
            if len(unique_member_ids) < 2:
                raise ConversationServiceError(
                    "A group conversation must contain at least 2 unique users."
                )
            resolved_name = name.strip() if name else None

        conversation = Conversation(type=conversation_type, name=resolved_name)
        db.add(conversation)
        # Flush to obtain conversation.id for the member rows without
        # committing the transaction yet.
        await db.flush()

        # Start the read cursor when the conversation is created so that
        # historical messages are never counted as unread.
        initial_read_at = datetime.now(timezone.utc)
        for uid in unique_member_ids:
            db.add(
                ConversationMember(
                    conversation_id=conversation.id,
                    user_id=uid,
                    last_read_at=initial_read_at,
                )
            )

        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            logger.info(
                "Integrity error creating conversation: type=%s members=%s",
                conversation_type,
                len(unique_member_ids),
            )
            if conversation_type == "direct":
                raise ConversationAlreadyExistsError(
                    "A direct conversation between these users already exists."
                ) from exc
            raise ConversationServiceError(
                "Failed to create conversation due to a constraint violation."
            ) from exc

        logger.info(
            "Conversation created: conversation_id=%s type=%s member_count=%s",
            conversation.id,
            conversation_type,
            len(unique_member_ids),
        )
        return await _get_conversation_with_members(db, conversation.id)

    except (
        InvalidConversationTypeError,
        UserNotFoundError,
        ConversationServiceError,
        ConversationAlreadyExistsError,
    ):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while creating conversation: creator_user_id=%s type=%s",
            creator_user_id,
            conversation_type,
        )
        raise ConversationServiceError(
            "Failed to create conversation due to a database error."
        ) from exc


async def get_conversation_by_id(
    db: AsyncSession, conversation_id: UUID, user_id: UUID
) -> Conversation:
    """
    Fetch a single conversation, scoped to its members.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        user_id: Identifier of the requesting user.

    Returns:
        The matching `Conversation`, with members/users eagerly loaded.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
        ConversationAccessDeniedError: If the conversation exists but the
            user is not a member.
        ConversationServiceError: For any unexpected database error.
    """
    try:
        await _get_conversation_or_raise(db, conversation_id)
        await _get_membership_or_raise(db, conversation_id, user_id)
        return await _get_conversation_with_members(db, conversation_id)

    except (ConversationNotFoundError, ConversationAccessDeniedError):
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while fetching conversation: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise ConversationServiceError(
            "Failed to fetch conversation due to a database error."
        ) from exc


async def get_user_conversations(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Conversation], int]:
    """Fetch a paginated list of a user's conversations with unread counts."""
    page, page_size = _validate_pagination(page, page_size)

    try:
        count_stmt = (
            select(func.count(func.distinct(Conversation.id)))
            .select_from(Conversation)
            .join(
                ConversationMember,
                ConversationMember.conversation_id == Conversation.id,
            )
            .where(ConversationMember.user_id == user_id)
        )
        total_result = await db.execute(count_stmt)
        total_count = total_result.scalar_one()

        offset = (page - 1) * page_size
        list_stmt = (
            select(Conversation)
            .join(
                ConversationMember,
                ConversationMember.conversation_id == Conversation.id,
            )
            .where(ConversationMember.user_id == user_id)
            .options(
                selectinload(Conversation.members).selectinload(
                    ConversationMember.user
                )
            )
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(list_stmt)
        conversations = list(result.scalars().unique().all())

        if conversations:
            conversation_ids = [conversation.id for conversation in conversations]
            unread_stmt = (
                select(
                    Message.conversation_id,
                    func.count(func.distinct(Message.id)).label("unread_count"),
                )
                .join(
                    ConversationMember,
                    ConversationMember.conversation_id == Message.conversation_id,
                )
                .where(
                    ConversationMember.user_id == user_id,
                    Message.conversation_id.in_(conversation_ids),
                    Message.sender_id != user_id,
                    ConversationMember.last_read_at.is_not(None),
                    Message.created_at > ConversationMember.last_read_at,
                )
                .group_by(Message.conversation_id)
            )
            unread_result = await db.execute(unread_stmt)
            unread_counts = {
                row.conversation_id: row.unread_count for row in unread_result
            }
            for conversation in conversations:
                conversation.unread_count = unread_counts.get(conversation.id, 0)

        return conversations, total_count

    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while listing conversations: user_id=%s page=%s page_size=%s",
            user_id,
            page,
            page_size,
        )
        raise ConversationServiceError(
            "Failed to fetch conversations due to a database error."
        ) from exc


async def mark_conversation_read(
    db: AsyncSession, conversation_id: UUID, user_id: UUID
) -> None:
    """Mark all messages currently in a conversation as read for this user."""
    try:
        await _get_conversation_or_raise(db, conversation_id)
        membership = await _get_membership_or_raise(db, conversation_id, user_id)
        membership.last_read_at = datetime.now(timezone.utc)
        await db.commit()
        logger.info(
            "Conversation marked as read: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
    except (ConversationNotFoundError, ConversationAccessDeniedError):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while marking conversation read: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise ConversationServiceError(
            "Failed to mark conversation as read due to a database error."
        ) from exc


async def add_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    user_id: UUID,
) -> ConversationMember:
    """
    Add a new member to a group conversation.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        requester_user_id: Identifier of the user requesting the addition;
            must already be a member.
        user_id: Identifier of the user to add.

    Returns:
        The newly created `ConversationMember`.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
        ConversationAccessDeniedError: If the requester is not a member.
        UserNotFoundError: If the requester or the new user does not exist
            or is inactive.
        ConversationServiceError: If the conversation is direct, if the
            user is already a member, or for any unexpected database error.
    """
    try:
        conversation = await _get_conversation_or_raise(db, conversation_id)
        await _get_membership_or_raise(db, conversation_id, requester_user_id)
        await _get_active_user_or_raise(db, requester_user_id)

        if conversation.type != "group":
            raise ConversationServiceError(
                "Members can only be added to group conversations."
            )

        await _get_active_user_or_raise(db, user_id)

        existing_membership = await _get_membership(db, conversation_id, user_id)
        if existing_membership is not None:
            logger.info(
                "Duplicate membership attempt: conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )
            raise ConversationServiceError(
                f"User {user_id} is already a member of conversation "
                f"{conversation_id}."
            )

        member = ConversationMember(
            conversation_id=conversation_id,
            user_id=user_id,
            last_read_at=datetime.now(timezone.utc),
        )
        db.add(member)

        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            logger.info(
                "Unique constraint violation adding member: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )
            raise ConversationServiceError(
                f"User {user_id} is already a member of conversation "
                f"{conversation_id}."
            ) from exc

        await db.refresh(member)

        logger.info(
            "Member added: conversation_id=%s user_id=%s", conversation_id, user_id
        )
        return member

    except (
        ConversationNotFoundError,
        ConversationAccessDeniedError,
        UserNotFoundError,
        ConversationServiceError,
    ):
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while adding member: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise ConversationServiceError(
            "Failed to add member due to a database error."
        ) from exc


async def remove_conversation_member(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    user_id: UUID,
) -> None:
    """
    Remove a member from a group conversation.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        requester_user_id: Identifier of the requesting user; must already
            be a member.
        user_id: Identifier of the member to remove.

    Raises:
        ConversationNotFoundError: If the conversation, or the target
            membership, does not exist.
        ConversationAccessDeniedError: If the requester is not a member.
        ConversationServiceError: If the conversation is direct, if removal
            would leave zero members, or for any unexpected database error.
    """
    try:
        conversation = await _get_conversation_or_raise(db, conversation_id)
        await _get_membership_or_raise(db, conversation_id, requester_user_id)

        if conversation.type != "group":
            raise ConversationServiceError(
                "Members can only be removed from group conversations."
            )

        target_membership = await _get_membership(db, conversation_id, user_id)
        if target_membership is None:
            logger.info(
                "Remove-member failed, not found: conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )
            raise ConversationNotFoundError(
                f"User {user_id} is not a member of conversation {conversation_id}."
            )

        count_result = await db.execute(
            select(func.count())
            .select_from(ConversationMember)
            .where(ConversationMember.conversation_id == conversation_id)
        )
        member_count = count_result.scalar_one()

        if member_count <= 1:
            raise ConversationServiceError(
                "Cannot remove the last remaining member of a conversation."
            )

        await db.delete(target_membership)
        await db.commit()

        logger.info(
            "Member removed: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    except (
        ConversationNotFoundError,
        ConversationAccessDeniedError,
        ConversationServiceError,
    ):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while removing member: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise ConversationServiceError(
            "Failed to remove member due to a database error."
        ) from exc


async def update_conversation(
    db: AsyncSession,
    conversation_id: UUID,
    requester_user_id: UUID,
    name: str | None = None,
) -> Conversation:
    """
    Update a group conversation's name.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation.
        requester_user_id: Identifier of the requesting user; must be a
            member of the conversation.
        name: New display name. Whitespace is trimmed. Pass `None` to leave
            the name unchanged.

    Returns:
        The updated `Conversation`, with members/users eagerly loaded.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
        ConversationAccessDeniedError: If the requester is not a member.
        ConversationServiceError: If attempting to rename a direct
            conversation, if the trimmed name is empty, or for any
            unexpected database error.
    """
    try:
        conversation = await _get_conversation_or_raise(db, conversation_id)
        await _get_membership_or_raise(db, conversation_id, requester_user_id)

        if name is not None:
            if conversation.type != "group":
                raise ConversationServiceError(
                    "Only group conversations can have their name changed."
                )

            trimmed_name = name.strip()
            if not trimmed_name:
                raise ConversationServiceError(
                    "Conversation name cannot be empty."
                )

            conversation.name = trimmed_name
            conversation.updated_at = datetime.now(timezone.utc)

        await db.commit()

        logger.info(
            "Conversation updated: conversation_id=%s requester_user_id=%s",
            conversation_id,
            requester_user_id,
        )
        return await _get_conversation_with_members(db, conversation_id)

    except (
        ConversationNotFoundError,
        ConversationAccessDeniedError,
        ConversationServiceError,
    ):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while updating conversation: conversation_id=%s",
            conversation_id,
        )
        raise ConversationServiceError(
            "Failed to update conversation due to a database error."
        ) from exc


async def leave_conversation(
    db: AsyncSession, conversation_id: UUID, user_id: UUID
) -> None:
    """
    Remove the calling user's own membership from a conversation.

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation to leave.
        user_id: Identifier of the user leaving.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
        ConversationAccessDeniedError: If the user is not currently a member.
        ConversationServiceError: For any unexpected database error.
    """
    try:
        await _get_conversation_or_raise(db, conversation_id)
        membership = await _get_membership_or_raise(db, conversation_id, user_id)

        await db.delete(membership)
        await db.commit()

        logger.info(
            "User left conversation: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    except (ConversationNotFoundError, ConversationAccessDeniedError):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while leaving conversation: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )
        raise ConversationServiceError(
            "Failed to leave conversation due to a database error."
        ) from exc


async def delete_conversation(
    db: AsyncSession, conversation_id: UUID, requester_user_id: UUID
) -> None:
    """
    Delete a conversation and its dependent records (via model cascades).

    Args:
        db: Active async database session.
        conversation_id: Identifier of the conversation to delete.
        requester_user_id: Identifier of the requesting user; must be a
            member of the conversation.

    Raises:
        ConversationNotFoundError: If the conversation does not exist.
        ConversationAccessDeniedError: If the requester is not a member.
        ConversationServiceError: For any unexpected database error.
    """
    try:
        conversation = await _get_conversation_or_raise(db, conversation_id)
        await _get_membership_or_raise(db, conversation_id, requester_user_id)

        await db.delete(conversation)
        await db.commit()

        logger.info(
            "Conversation deleted: conversation_id=%s requester_user_id=%s",
            conversation_id,
            requester_user_id,
        )

    except (ConversationNotFoundError, ConversationAccessDeniedError):
        await db.rollback()
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while deleting conversation: conversation_id=%s",
            conversation_id,
        )
        raise ConversationServiceError(
            "Failed to delete conversation due to a database error."
        ) from exc
