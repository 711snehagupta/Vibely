"""
backend/app/services/follow_service.py

Async service layer for managing user follow relationships.

Responsibilities:
    - Create a follow relationship on behalf of an authenticated user.
    - Remove the authenticated user's own follow relationship.
    - Fetch a single follow relationship (existence checks).
    - Fetch paginated lists of followers and following, with the related
      user preloaded.

This module intentionally contains no FastAPI route definitions, no
authentication logic, no Pydantic schema definitions, and no notification /
unrelated business logic. It only deals with persistence concerns around the
`Follow` model.

Relationship meaning:
    - `follower_id`  -> the authenticated user who initiates the follow
    - `following_id` -> the target user being followed
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.follow import Follow
from app.model.user import User
from app.schema.follow import FollowCreateRequest
from app.services.notification import create_notification

logger = logging.getLogger(__name__)


class FollowServiceError(Exception):
    """Base exception for all follow-service related errors."""


class UserNotFoundError(FollowServiceError):
    """Raised when the target user does not exist or is not active."""


class AlreadyFollowingError(FollowServiceError):
    """Raised when a user attempts to follow someone they already follow."""


class FollowNotFoundError(FollowServiceError):
    """Raised when an expected follow relationship does not exist."""


class CannotFollowSelfError(FollowServiceError):
    """Raised when a user attempts to follow themselves."""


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
    target = result.scalar_one_or_none()

    if target is None:
        logger.info("User lookup failed: user_id=%s does not exist", user_id)
        raise UserNotFoundError(f"User {user_id} does not exist.")

    if not getattr(target, "is_active", True):
        logger.info("User lookup failed: user_id=%s is not active", user_id)
        raise UserNotFoundError(f"User {user_id} is not active.")

    return target


async def follow_user(
    db: AsyncSession,
    user: User,
    data: FollowCreateRequest,
) -> Follow:
    """
    Create a follow relationship from the authenticated user to a target user.

    The `user` must come from the authentication layer; the client-supplied
    payload (`data`) must never be trusted to specify the follower id.

    Args:
        db: Active async database session.
        user: The authenticated user initiating the follow.
        data: Validated request payload containing the target user id
            (`following_id`).

    Returns:
        The newly created `Follow` instance, with `Follow.following` and
        `Follow.follower` eagerly loaded.

    Raises:
        CannotFollowSelfError: If the user attempts to follow themselves.
        UserNotFoundError: If the target user does not exist or is inactive.
        AlreadyFollowingError: If the user already follows the target.
        FollowServiceError: For any unexpected database error.
    """
    following_id: UUID = data.following_id

    if following_id == user.id:
        logger.info("Self-follow attempt blocked: user_id=%s", user.id)
        raise CannotFollowSelfError("A user cannot follow themselves.")

    try:
        await _get_active_user_or_raise(db, following_id)

        existing = await get_follow(
            db, follower_id=user.id, following_id=following_id
        )
        if existing is not None:
            logger.info(
                "Duplicate follow attempt: follower_id=%s following_id=%s",
                user.id,
                following_id,
            )
            raise AlreadyFollowingError(
                f"User {user.id} already follows user {following_id}."
            )

        follow = Follow(follower_id=user.id, following_id=following_id)
        db.add(follow)

        try:
            await db.commit()
        except IntegrityError as exc:
            # Guards against a race condition where two concurrent requests
            # pass the existence check above and both attempt to insert,
            # relying on the DB-level UniqueConstraint(follower_id, following_id).
            await db.rollback()
            logger.info(
                "Unique constraint violation creating follow: "
                "follower_id=%s following_id=%s",
                user.id,
                following_id,
            )
            raise AlreadyFollowingError(
                f"User {user.id} already follows user {following_id}."
            ) from exc

        # Create a notification for the user who was followed.
        # Notification failure must not undo or break a successful follow.
        try:
            await create_notification(
                db=db,
                user_id=following_id,
                notification_type="follow",
                title="New follower",
                message=f"{user.username} started following you.",
                actor_user_id=user.id,
            )
        except Exception:
            logger.exception(
                "Failed to create follow notification: "
                "follower_id=%s following_id=%s",
                user.id,
                following_id,
            )

        # Reload with related users eagerly loaded so callers can safely
        # serialize the result without triggering lazy-load I/O.
        result = await db.execute(
            select(Follow)
            .options(
                selectinload(Follow.follower),
                selectinload(Follow.following),
            )
            .where(Follow.id == follow.id)
        )
        refreshed = result.scalar_one()

        logger.info(
            "Follow created: follower_id=%s following_id=%s", user.id, following_id
        )
        return refreshed

    except (CannotFollowSelfError, UserNotFoundError, AlreadyFollowingError):
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while creating follow: follower_id=%s following_id=%s",
            user.id,
            following_id,
        )
        raise FollowServiceError(
            "Failed to create follow due to a database error."
        ) from exc


async def unfollow_user(db: AsyncSession, following_id: UUID, user: User) -> None:
    """
    Remove the authenticated user's follow relationship toward a target user.

    Only the authenticated user's own follow relationship may be removed;
    there is no mechanism here to remove another user's follow.

    Args:
        db: Active async database session.
        following_id: Identifier of the user being unfollowed.
        user: The authenticated user requesting the unfollow.

    Raises:
        FollowNotFoundError: If no matching follow relationship exists.
        FollowServiceError: For any unexpected database error.
    """
    try:
        result = await db.execute(
            select(Follow).where(
                Follow.follower_id == user.id, Follow.following_id == following_id
            )
        )
        follow = result.scalar_one_or_none()

        if follow is None:
            logger.info(
                "Unfollow failed, not found: follower_id=%s following_id=%s",
                user.id,
                following_id,
            )
            raise FollowNotFoundError(
                f"Follow relationship from {user.id} to {following_id} "
                "does not exist."
            )

        await db.delete(follow)
        await db.commit()

        logger.info(
            "Follow removed: follower_id=%s following_id=%s", user.id, following_id
        )

    except FollowNotFoundError:
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while removing follow: follower_id=%s following_id=%s",
            user.id,
            following_id,
        )
        raise FollowServiceError(
            "Failed to remove follow due to a database error."
        ) from exc


async def get_follow(
    db: AsyncSession, follower_id: UUID, following_id: UUID
) -> Follow | None:
    """
    Fetch a single follow relationship, if it exists.

    Args:
        db: Active async database session.
        follower_id: Identifier of the following user (follower).
        following_id: Identifier of the followed user (target).

    Returns:
        The matching `Follow` instance, or `None` if not found.

    Raises:
        FollowServiceError: For any unexpected database error.
    """
    try:
        result = await db.execute(
            select(Follow).where(
                Follow.follower_id == follower_id,
                Follow.following_id == following_id,
            )
        )
        return result.scalar_one_or_none()
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while fetching follow: follower_id=%s following_id=%s",
            follower_id,
            following_id,
        )
        raise FollowServiceError(
            "Failed to fetch follow due to a database error."
        ) from exc


async def get_followers(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Follow], int]:
    """
    Fetch a paginated list of a user's followers.

    Each returned `Follow` row represents someone who follows `user_id`;
    `Follow.follower` is eagerly loaded so caller can access follower details.

    Args:
        db: Active async database session.
        user_id: Identifier of the user whose followers are being listed.
        page: 1-indexed page number (must be >= 1).
        page_size: Number of items per page (must be between 1 and 100).

    Returns:
        A tuple of (follows, total_count), ordered by created_at DESC,
        then id DESC.

    Raises:
        FollowServiceError: If pagination parameters are invalid, or for any
            unexpected database error.
    """
    _validate_pagination(page, page_size)

    try:
        # Only include followers whose accounts are currently active.
        count_result = await db.execute(
            select(func.count())
            .select_from(Follow)
            .join(User, Follow.follower_id == User.id)
            .where(
                Follow.following_id == user_id,
                User.is_active.is_(True),
            )
        )
        total_count = count_result.scalar_one()

        offset = (page - 1) * page_size

        result = await db.execute(
            select(Follow)
            .join(User, Follow.follower_id == User.id)
            .options(selectinload(Follow.follower))
            .where(
                Follow.following_id == user_id,
                User.is_active.is_(True),
            )
            .order_by(Follow.created_at.desc(), Follow.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        followers = list(result.scalars().all())

        return followers, total_count

    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while listing followers: user_id=%s page=%s page_size=%s",
            user_id,
            page,
            page_size,
        )
        raise FollowServiceError(
            "Failed to fetch followers due to a database error."
        ) from exc


async def get_following(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Follow], int]:
    """
    Fetch a paginated list of users that `user_id` is following.

    Each returned `Follow` row represents a user that `user_id` follows;
    `Follow.following` is eagerly loaded so caller can access target user
    details.

    Args:
        db: Active async database session.
        user_id: Identifier of the user whose following list is requested.
        page: 1-indexed page number (must be >= 1).
        page_size: Number of items per page (must be between 1 and 100).

    Returns:
        A tuple of (follows, total_count), ordered by created_at DESC,
        then id DESC.

    Raises:
        FollowServiceError: If pagination parameters are invalid, or for any
            unexpected database error.
    """
    _validate_pagination(page, page_size)

    try:
        # Only include accounts that are currently active.
        count_result = await db.execute(
            select(func.count())
            .select_from(Follow)
            .join(User, Follow.following_id == User.id)
            .where(
                Follow.follower_id == user_id,
                User.is_active.is_(True),
            )
        )
        total_count = count_result.scalar_one()

        offset = (page - 1) * page_size

        result = await db.execute(
            select(Follow)
            .join(User, Follow.following_id == User.id)
            .options(selectinload(Follow.following))
            .where(
                Follow.follower_id == user_id,
                User.is_active.is_(True),
            )
            .order_by(Follow.created_at.desc(), Follow.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        following = list(result.scalars().all())

        return following, total_count

    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while listing following: user_id=%s page=%s page_size=%s",
            user_id,
            page,
            page_size,
        )
        raise FollowServiceError(
            "Failed to fetch following due to a database error."
        ) from exc


def _validate_pagination(page: int, page_size: int) -> None:
    """
    Validate pagination parameters.

    Args:
        page: 1-indexed page number.
        page_size: Number of items per page.

    Raises:
        FollowServiceError: If `page` is < 1 or `page_size` is not in [1, 100].
    """
    if page < 1:
        raise FollowServiceError("page must be >= 1.")
    if not (1 <= page_size <= 100):
        raise FollowServiceError("page_size must be between 1 and 100.")