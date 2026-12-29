
"""
Vibely Backend - Like Service

Async service layer for managing post likes and like notifications.
"""

from __future__ import annotations

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.like import Like
from app.model.post import Post
from app.model.user import User
from app.model.notification import Notification
from app.schema.like import LikeCreateRequest


logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Service-level exceptions
# ---------------------------------------------------------------------------

class LikeServiceError(Exception):
    """Base exception for all like-service related errors."""


class LikeAlreadyExistsError(LikeServiceError):
    """Raised when a user attempts to like a post they already liked."""


class LikeNotFoundError(LikeServiceError):
    """Raised when an expected like does not exist."""


class PostNotFoundError(LikeServiceError):
    """Raised when the referenced post does not exist or is archived."""


# ---------------------------------------------------------------------------
# Pagination helper
# ---------------------------------------------------------------------------

def _normalize_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:

    safe_page = page if page >= 1 else 1

    safe_page_size = (
        page_size if page_size >= 1 else DEFAULT_PAGE_SIZE
    )

    safe_page_size = min(safe_page_size, MAX_PAGE_SIZE)

    return safe_page, safe_page_size


# ---------------------------------------------------------------------------
# Post helper
# ---------------------------------------------------------------------------

async def _get_active_post_or_raise(
    db: AsyncSession,
    post_id: UUID,
) -> Post:

    result = await db.execute(
        select(Post).where(
            Post.id == post_id,
            Post.is_archived.is_(False),
        )
    )

    post = result.scalar_one_or_none()

    if post is None:
        raise PostNotFoundError(
            "Post not found or is archived."
        )

    return post


# ---------------------------------------------------------------------------
# Create like + notification
# ---------------------------------------------------------------------------

async def create_like(
    db: AsyncSession,
    user: User,
    data: LikeCreateRequest,
) -> Like:

    post_id = data.post_id

    post = await _get_active_post_or_raise(
        db,
        post_id,
    )

    try:
        existing_like = await get_like(
            db,
            post_id=post_id,
            user_id=user.id,
        )

        if existing_like is not None:
            raise LikeAlreadyExistsError(
                "You have already liked this post."
            )

        like = Like(
            user_id=user.id,
            post_id=post_id,
        )

        db.add(like)

        # Create notification only when another user likes the post.
        if post.user_id != user.id:
            notification = Notification(
                user_id=post.user_id,
                actor_user_id=user.id,
                post_id=post.id,
                type="like",
                title="New like",
                message=f"{user.username} liked your post.",
            )

            db.add(notification)

        try:
            # Like and notification are saved together.
            await db.commit()

        except IntegrityError as exc:
            await db.rollback()

            logger.info(
                "Duplicate like prevented: user_id=%s post_id=%s",
                user.id,
                post_id,
            )

            raise LikeAlreadyExistsError(
                "You have already liked this post."
            ) from exc

    except (
        PostNotFoundError,
        LikeAlreadyExistsError,
    ):
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while creating like: "
            "user_id=%s post_id=%s",
            user.id,
            post_id,
        )

        raise LikeServiceError(
            "Failed to create like due to a database error."
        ) from exc

    result = await db.execute(
        select(Like)
        .options(selectinload(Like.user))
        .where(Like.id == like.id)
    )

    created_like = result.scalar_one()

    logger.info(
        "Like created: user_id=%s post_id=%s",
        user.id,
        post_id,
    )

    return created_like


# ---------------------------------------------------------------------------
# Remove like
# ---------------------------------------------------------------------------

async def remove_like(
    db: AsyncSession,
    post_id: UUID,
    user: User,
) -> None:

    try:
        result = await db.execute(
            select(Like).where(
                Like.post_id == post_id,
                Like.user_id == user.id,
            )
        )

        like = result.scalar_one_or_none()

        if like is None:
            raise LikeNotFoundError("Like not found.")

        await db.delete(like)
        await db.commit()

        logger.info(
            "Like removed: user_id=%s post_id=%s",
            user.id,
            post_id,
        )

    except LikeNotFoundError:
        raise

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while removing like: "
            "user_id=%s post_id=%s",
            user.id,
            post_id,
        )

        raise LikeServiceError(
            "Failed to remove like due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get single like
# ---------------------------------------------------------------------------

async def get_like(
    db: AsyncSession,
    post_id: UUID,
    user_id: UUID,
) -> Like | None:

    try:
        result = await db.execute(
            select(Like).where(
                Like.post_id == post_id,
                Like.user_id == user_id,
            )
        )

        return result.scalar_one_or_none()

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while fetching like: "
            "user_id=%s post_id=%s",
            user_id,
            post_id,
        )

        raise LikeServiceError(
            "Failed to fetch like due to a database error."
        ) from exc


# ---------------------------------------------------------------------------
# Get post likes
# ---------------------------------------------------------------------------

async def get_post_likes(
    db: AsyncSession,
    post_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[Like], int]:

    page, page_size = _normalize_pagination(
        page,
        page_size,
    )

    offset = (page - 1) * page_size

    await _get_active_post_or_raise(
        db,
        post_id,
    )

    try:
        count_result = await db.execute(
            select(func.count())
            .select_from(Like)
            .where(Like.post_id == post_id)
        )

        total_count = count_result.scalar_one()

        result = await db.execute(
            select(Like)
            .options(selectinload(Like.user))
            .where(Like.post_id == post_id)
            .order_by(
                Like.created_at.desc(),
                Like.id.desc(),
            )
            .offset(offset)
            .limit(page_size)
        )

        likes = list(result.scalars().all())

        return likes, total_count

    except SQLAlchemyError as exc:
        await db.rollback()

        logger.exception(
            "Database error while listing likes: "
            "post_id=%s page=%s page_size=%s",
            post_id,
            page,
            page_size,
        )

        raise LikeServiceError(
            "Failed to fetch likes due to a database error."
        ) from exc
