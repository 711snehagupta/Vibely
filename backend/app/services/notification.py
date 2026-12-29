"""
Async service layer for managing user notifications.

Responsibilities:
    - Create notifications for recipient users.
    - Fetch a single notification scoped to its recipient.
    - Fetch paginated notifications with total and unread counts.
    - Mark one notification or all notifications as read.
    - Delete notifications.

This module intentionally contains:
    - No FastAPI route definitions
    - No authentication logic
    - No Pydantic schema definitions

It only contains notification persistence and business logic.
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.notification import Notification
from app.model.post import Post
from app.model.user import User

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ALLOWED_NOTIFICATION_TYPES: frozenset[str] = frozenset(
    {
        "like",
        "comment",
        "follow",
        "mention",
        "system",
    }
)

MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class NotificationServiceError(Exception):
    """Base exception for notification-service errors."""


class NotificationNotFoundError(NotificationServiceError):
    """Raised when a notification cannot be found for the requesting user."""


class UnauthorizedNotificationAccessError(NotificationServiceError):
    """
    Raised when a user attempts to access a notification
    that does not belong to them.
    """

    pass


class InvalidNotificationTypeError(NotificationServiceError):
    """Raised when an unsupported notification type is supplied."""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _validate_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    """
    Validate and normalize pagination values.

    Args:
        page: 1-indexed page number.
        page_size: Number of notifications per page.

    Returns:
        Tuple containing validated page and page_size.

    Raises:
        NotificationServiceError:
            If page or page_size is less than 1.
    """
    if page < 1:
        raise NotificationServiceError("page must be >= 1.")

    if page_size < 1:
        raise NotificationServiceError("page_size must be >= 1.")

    if page_size > MAX_PAGE_SIZE:
        page_size = MAX_PAGE_SIZE

    return page, page_size


async def _get_active_user_or_raise(
    db: AsyncSession,
    user_id: UUID,
) -> User:
    """
    Fetch an active user by UUID.

    Args:
        db: Active async database session.
        user_id: User UUID.

    Returns:
        Active User ORM object.

    Raises:
        NotificationServiceError:
            If the user does not exist or is inactive.
    """
    result = await db.execute(
        select(User).where(User.id == user_id)
    )

    user = result.scalar_one_or_none()

    if user is None:
        logger.info(
            "Notification user lookup failed: user_id=%s does not exist",
            user_id,
        )
        raise NotificationServiceError(
            f"User {user_id} does not exist."
        )

    if not getattr(user, "is_active", True):
        logger.info(
            "Notification user lookup failed: user_id=%s is inactive",
            user_id,
        )
        raise NotificationServiceError(
            f"User {user_id} is not active."
        )

    return user


async def _get_post_or_raise(
    db: AsyncSession,
    post_id: UUID,
) -> Post:
    """
    Fetch a post by UUID.

    Args:
        db: Active async database session.
        post_id: Post UUID.

    Returns:
        Post ORM object.

    Raises:
        NotificationServiceError:
            If the post does not exist.
    """
    result = await db.execute(
        select(Post).where(Post.id == post_id)
    )

    post = result.scalar_one_or_none()

    if post is None:
        logger.info(
            "Notification post lookup failed: post_id=%s does not exist",
            post_id,
        )
        raise NotificationServiceError(
            f"Post {post_id} does not exist."
        )

    return post


async def _get_notification_for_user(
    db: AsyncSession,
    notification_id: UUID,
    user_id: UUID,
) -> Notification:
    """
    Fetch a notification belonging to a specific recipient.

    The actor relationship is eagerly loaded to prevent async
    lazy-loading / MissingGreenlet errors during response serialization.

    Args:
        db: Active async database session.
        notification_id: Notification UUID.
        user_id: Recipient user UUID.

    Returns:
        Notification ORM object.

    Raises:
        NotificationNotFoundError:
            If the notification does not belong to the user or does not exist.
    """
    result = await db.execute(
        select(Notification)
        .options(
            selectinload(Notification.actor),
        )
        .where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )

    notification = result.scalar_one_or_none()

    if notification is None:
        logger.info(
            "Notification lookup failed: notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )
        raise NotificationNotFoundError(
            f"Notification {notification_id} does not exist "
            f"for user {user_id}."
        )

    return notification


# ---------------------------------------------------------------------------
# Create notification
# ---------------------------------------------------------------------------


async def create_notification(
    db: AsyncSession,
    user_id: UUID,
    notification_type: str,
    title: str,
    message: str,
    actor_user_id: UUID | None = None,
    post_id: UUID | None = None,
) -> Notification:
    """
    Create a notification for a recipient user.

    Args:
        db: Active async database session.
        user_id: Recipient user UUID.
        notification_type:
            One of:
            like, comment, follow, mention, system.
        title: Notification title.
        message: Notification message.
        actor_user_id:
            Optional UUID of the user who triggered the notification.
        post_id:
            Optional UUID of the related post.

    Returns:
        Newly created Notification ORM object with actor eagerly loaded.

    Raises:
        InvalidNotificationTypeError:
            If notification_type is not supported.
        NotificationServiceError:
            If related users/post do not exist or a database error occurs.
    """
    if notification_type not in ALLOWED_NOTIFICATION_TYPES:
        logger.info(
            "Invalid notification type: type=%s",
            notification_type,
        )

        raise InvalidNotificationTypeError(
            f"Invalid notification_type '{notification_type}'. "
            f"Allowed types: {sorted(ALLOWED_NOTIFICATION_TYPES)}."
        )

    if not title or not title.strip():
        raise NotificationServiceError(
            "Notification title cannot be empty."
        )

    if not message or not message.strip():
        raise NotificationServiceError(
            "Notification message cannot be empty."
        )

    try:
        # Validate recipient.
        await _get_active_user_or_raise(
            db=db,
            user_id=user_id,
        )

        # Validate actor, if provided.
        if actor_user_id is not None:
            await _get_active_user_or_raise(
                db=db,
                user_id=actor_user_id,
            )

        # Validate related post, if provided.
        if post_id is not None:
            await _get_post_or_raise(
                db=db,
                post_id=post_id,
            )

        notification = Notification(
            user_id=user_id,
            actor_user_id=actor_user_id,
            post_id=post_id,
            type=notification_type,
            title=title.strip(),
            message=message.strip(),
            is_read=False,
        )

        db.add(notification)

        await db.commit()

        # Re-fetch with actor eagerly loaded.
        notification = await _get_notification_for_user(
            db=db,
            notification_id=notification.id,
            user_id=user_id,
        )

        logger.info(
            "Notification created: user_id=%s type=%s "
            "actor_user_id=%s post_id=%s",
            user_id,
            notification_type,
            actor_user_id,
            post_id,
        )

        return notification

    except (
        InvalidNotificationTypeError,
        NotificationServiceError,
    ):
        await db.rollback()
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while creating notification: "
            "user_id=%s type=%s",
            user_id,
            notification_type,
        )

        raise NotificationServiceError(
            "Failed to create notification due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get single notification
# ---------------------------------------------------------------------------


async def get_notification_by_id(
    db: AsyncSession,
    notification_id: UUID,
    user_id: UUID,
) -> Notification:
    """
    Fetch one notification belonging to a specific user.

    Args:
        db: Active async database session.
        notification_id: Notification UUID.
        user_id: Requesting user's UUID.

    Returns:
        Notification ORM object with actor eagerly loaded.

    Raises:
        NotificationNotFoundError:
            If the notification does not belong to the user.
    """
    try:
        return await _get_notification_for_user(
            db=db,
            notification_id=notification_id,
            user_id=user_id,
        )

    except NotificationNotFoundError:
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while fetching notification: "
            "notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )

        raise NotificationServiceError(
            "Failed to fetch notification due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get user's notifications
# ---------------------------------------------------------------------------


async def get_user_notifications(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Notification], int, int]:
    """
    Fetch a user's notifications with pagination.

    Args:
        db: Active async database session.
        user_id: User UUID.
        page: 1-indexed page number.
        page_size: Number of records per page.

    Returns:
        Tuple:
            notifications
            total_count
            unread_count

    Raises:
        NotificationServiceError:
            If pagination is invalid or a database error occurs.
    """
    page, page_size = _validate_pagination(
        page=page,
        page_size=page_size,
    )

    try:
        # Total notification count.
        total_result = await db.execute(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user_id,
            )
        )

        total_count = total_result.scalar_one()

        # Unread notification count.
        unread_result = await db.execute(
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )

        unread_count = unread_result.scalar_one()

        # Pagination offset.
        offset = (page - 1) * page_size

        # Fetch notifications.
        result = await db.execute(
            select(Notification)
            .options(
                selectinload(Notification.actor),
            )
            .where(
                Notification.user_id == user_id,
            )
            .order_by(
                Notification.created_at.desc(),
                Notification.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        notifications = list(
            result.scalars().all()
        )

        return (
            notifications,
            total_count,
            unread_count,
        )

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while listing notifications: "
            "user_id=%s page=%s page_size=%s",
            user_id,
            page,
            page_size,
        )

        raise NotificationServiceError(
            "Failed to fetch notifications due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Mark one notification as read
# ---------------------------------------------------------------------------


async def mark_notification_read(
    db: AsyncSession,
    notification_id: UUID,
    user_id: UUID,
) -> Notification:
    """
    Mark one notification as read.

    Only the notification recipient can perform this operation.

    Args:
        db: Active async database session.
        notification_id: Notification UUID.
        user_id: Recipient user UUID.

    Returns:
        Updated Notification ORM object with actor eagerly loaded.

    Raises:
        NotificationNotFoundError:
            If the notification does not belong to the user.
    """
    try:
        notification = await _get_notification_for_user(
            db=db,
            notification_id=notification_id,
            user_id=user_id,
        )

        if not notification.is_read:
            notification.is_read = True

            await db.commit()

        # Re-fetch to guarantee the actor relationship is loaded
        # and the returned ORM object is serialization-safe.
        notification = await _get_notification_for_user(
            db=db,
            notification_id=notification_id,
            user_id=user_id,
        )

        logger.info(
            "Notification marked as read: "
            "notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )

        return notification

    except NotificationNotFoundError:
        await db.rollback()
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while marking notification as read: "
            "notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )

        raise NotificationServiceError(
            "Failed to mark notification as read due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Mark all notifications as read
# ---------------------------------------------------------------------------


async def mark_all_notifications_read(
    db: AsyncSession,
    user_id: UUID,
) -> int:
    """
    Mark all unread notifications for a user as read.

    Uses a single SQL UPDATE query instead of loading every notification.

    Args:
        db: Active async database session.
        user_id: User UUID.

    Returns:
        Number of notifications updated.
    """
    try:
        statement = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(
                is_read=True,
            )
            .execution_options(
                synchronize_session=False,
            )
        )

        result = await db.execute(statement)

        await db.commit()

        updated_count = result.rowcount or 0

        logger.info(
            "All notifications marked as read: "
            "user_id=%s updated_count=%s",
            user_id,
            updated_count,
        )

        return updated_count

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while marking all notifications as read: "
            "user_id=%s",
            user_id,
        )

        raise NotificationServiceError(
            "Failed to mark all notifications as read "
            "due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Delete notification
# ---------------------------------------------------------------------------


async def delete_notification(
    db: AsyncSession,
    notification_id: UUID,
    user_id: UUID,
) -> None:
    """
    Delete one notification belonging to the requesting user.

    Args:
        db: Active async database session.
        notification_id: Notification UUID.
        user_id: Recipient user UUID.

    Raises:
        NotificationNotFoundError:
            If the notification does not belong to the user.
    """
    try:
        result = await db.execute(
            select(Notification.id).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )

        notification_id_found = result.scalar_one_or_none()

        if notification_id_found is None:
            logger.info(
                "Notification delete failed: "
                "notification_id=%s user_id=%s",
                notification_id,
                user_id,
            )

            raise NotificationNotFoundError(
                f"Notification {notification_id} does not exist "
                f"for user {user_id}."
            )

        await db.execute(
            delete(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )

        await db.commit()

        logger.info(
            "Notification deleted: "
            "notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )

    except NotificationNotFoundError:
        await db.rollback()
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while deleting notification: "
            "notification_id=%s user_id=%s",
            notification_id,
            user_id,
        )

        raise NotificationServiceError(
            "Failed to delete notification due to a database error."
        ) from exc