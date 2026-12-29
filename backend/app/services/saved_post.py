"""
backend/app/services/saved_post_service.py

Async service layer for managing a user's saved posts (bookmarks).

Responsibilities:
    - Save a post on behalf of an authenticated user.
    - Remove the authenticated user's own saved-post record.
    - Fetch a single saved-post record (existence checks).
    - Fetch a paginated list of a user's saved posts, with the related
      user and post preloaded.

This module intentionally contains no FastAPI route definitions, no
authentication logic, no Pydantic schema definitions, and no notification /
unrelated business logic. It only deals with persistence concerns around the
`SavedPost` model.
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.post import Post
from app.model.saved_post import SavedPost
from app.model.user import User
from app.schema.saved_post import SavedPostCreateRequest

logger = logging.getLogger(__name__)


class SavedPostServiceError(Exception):
    """Base exception for all saved-post-service related errors."""


class PostNotFoundError(SavedPostServiceError):
    """Raised when the referenced post does not exist or is archived."""


class SavedPostAlreadyExistsError(SavedPostServiceError):
    """Raised when a user attempts to save a post they have already saved."""


class SavedPostNotFoundError(SavedPostServiceError):
    """Raised when an expected saved-post record does not exist."""


async def _get_active_post_or_raise(db: AsyncSession, post_id: UUID) -> Post:
    """
    Fetch a post by id, ensuring it exists and is not archived.

    Args:
        db: Active async database session.
        post_id: Identifier of the post to look up.

    Returns:
        The matching `Post` instance.

    Raises:
        PostNotFoundError: If the post does not exist or is archived.
    """
    result = await db.execute(select(Post).where(Post.id == post_id))
    post = result.scalar_one_or_none()

    if post is None:
        logger.info("Post lookup failed: post_id=%s does not exist", post_id)
        raise PostNotFoundError(f"Post {post_id} does not exist.")

    if getattr(post, "is_archived", False):
        logger.info("Post lookup failed: post_id=%s is archived", post_id)
        raise PostNotFoundError(f"Post {post_id} is archived.")

    return post


async def save_post(
    db: AsyncSession,
    user: User,
    data: SavedPostCreateRequest,
) -> SavedPost:
    """
    Save a post on behalf of the authenticated user.

    The `user` must come from the authentication layer; the client-supplied
    payload (`data`) must never be trusted to specify a user id.

    Args:
        db: Active async database session.
        user: The authenticated user saving the post.
        data: Validated request payload containing the target post id.

    Returns:
        The newly created `SavedPost` instance, with `SavedPost.user` and
        `SavedPost.post` eagerly loaded.

    Raises:
        PostNotFoundError: If the target post does not exist or is archived.
        SavedPostAlreadyExistsError: If the user has already saved this post.
        SavedPostServiceError: For any unexpected database error.
    """
    post_id: UUID = data.post_id

    try:
        await _get_active_post_or_raise(db, post_id)

        existing = await get_saved_post(db, post_id=post_id, user_id=user.id)
        if existing is not None:
            logger.info(
                "Duplicate save attempt: user_id=%s post_id=%s", user.id, post_id
            )
            raise SavedPostAlreadyExistsError(
                f"User {user.id} has already saved post {post_id}."
            )

        saved_post = SavedPost(user_id=user.id, post_id=post_id)
        db.add(saved_post)

        try:
            await db.commit()
        except IntegrityError as exc:
            # Guards against a race condition where two concurrent requests
            # pass the existence check above and both attempt to insert,
            # relying on the DB-level UniqueConstraint(user_id, post_id).
            await db.rollback()
            logger.info(
                "Unique constraint violation saving post: user_id=%s post_id=%s",
                user.id,
                post_id,
            )
            raise SavedPostAlreadyExistsError(
                f"User {user.id} has already saved post {post_id}."
            ) from exc

        # Reload with related user and post eagerly loaded so callers can
        # safely serialize the result without triggering lazy-load I/O.
        result = await db.execute(
            select(SavedPost)
            .options(
                selectinload(SavedPost.user),
                selectinload(SavedPost.post),
            )
            .where(SavedPost.id == saved_post.id)
        )
        refreshed = result.scalar_one()

        logger.info("Post saved: user_id=%s post_id=%s", user.id, post_id)
        return refreshed

    except (PostNotFoundError, SavedPostAlreadyExistsError):
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while saving post: user_id=%s post_id=%s",
            user.id,
            post_id,
        )
        raise SavedPostServiceError(
            "Failed to save post due to a database error."
        ) from exc


async def unsave_post(db: AsyncSession, post_id: UUID, user: User) -> None:
    """
    Remove the authenticated user's saved-post record for a given post.

    Only the authenticated user's own saved-post record may be removed;
    there is no mechanism here to remove another user's saved post.

    Args:
        db: Active async database session.
        post_id: Identifier of the post to unsave.
        user: The authenticated user requesting removal.

    Raises:
        SavedPostNotFoundError: If no matching saved-post record exists.
        SavedPostServiceError: For any unexpected database error.
    """
    try:
        result = await db.execute(
            select(SavedPost).where(
                SavedPost.post_id == post_id, SavedPost.user_id == user.id
            )
        )
        saved_post = result.scalar_one_or_none()

        if saved_post is None:
            logger.info(
                "Unsave failed, not found: user_id=%s post_id=%s",
                user.id,
                post_id,
            )
            raise SavedPostNotFoundError(
                f"Saved post by user {user.id} for post {post_id} does not exist."
            )

        await db.delete(saved_post)
        await db.commit()

        logger.info("Saved post removed: user_id=%s post_id=%s", user.id, post_id)

    except SavedPostNotFoundError:
        raise
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while removing saved post: user_id=%s post_id=%s",
            user.id,
            post_id,
        )
        raise SavedPostServiceError(
            "Failed to remove saved post due to a database error."
        ) from exc


async def get_saved_post(
    db: AsyncSession, post_id: UUID, user_id: UUID
) -> SavedPost | None:
    """
    Fetch a single saved-post record for a given post and user, if it exists.

    Args:
        db: Active async database session.
        post_id: Identifier of the post.
        user_id: Identifier of the user.

    Returns:
        The matching `SavedPost` instance, or `None` if not found.

    Raises:
        SavedPostServiceError: For any unexpected database error.
    """
    try:
        result = await db.execute(
            select(SavedPost).where(
                SavedPost.post_id == post_id, SavedPost.user_id == user_id
            )
        )
        return result.scalar_one_or_none()
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while fetching saved post: user_id=%s post_id=%s",
            user_id,
            post_id,
        )
        raise SavedPostServiceError(
            "Failed to fetch saved post due to a database error."
        ) from exc


async def get_user_saved_posts(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[SavedPost], int]:
    """
    Fetch a paginated list of a user's saved posts, most recent first.

    Args:
        db: Active async database session.
        user_id: Identifier of the user whose saved posts are being listed.
        page: 1-indexed page number (must be >= 1).
        page_size: Number of items per page (must be between 1 and 100).

    Returns:
        A tuple of (saved_posts, total_count), where `saved_posts` is the
        page of `SavedPost` instances (with `SavedPost.user` and
        `SavedPost.post` eagerly loaded) and `total_count` is the total
        number of posts saved by the user.

    Raises:
        SavedPostServiceError: If pagination parameters are invalid, or for
            any unexpected database error.
    """
    if page < 1:
        raise SavedPostServiceError("page must be >= 1.")
    if not (1 <= page_size <= 100):
        raise SavedPostServiceError("page_size must be between 1 and 100.")

    try:
        count_result = await db.execute(
            select(func.count())
            .select_from(SavedPost)
            .where(SavedPost.user_id == user_id)
        )
        total_count = count_result.scalar_one()

        offset = (page - 1) * page_size

        result = await db.execute(
            select(SavedPost)
            .options(
                selectinload(SavedPost.user),
                selectinload(SavedPost.post),
            )
            .where(SavedPost.user_id == user_id)
            .order_by(SavedPost.created_at.desc(), SavedPost.id.desc())
            .offset(offset)
            .limit(page_size)
        )
        saved_posts = list(result.scalars().all())

        return saved_posts, total_count

    except SQLAlchemyError as exc:
        await db.rollback()
        logger.exception(
            "Database error while listing saved posts: "
            "user_id=%s page=%s page_size=%s",
            user_id,
            page,
            page_size,
        )
        raise SavedPostServiceError(
            "Failed to fetch saved posts due to a database error."
        ) from exc