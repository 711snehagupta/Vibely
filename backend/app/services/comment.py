
"""
Vibely Backend - Comment Service

Comment-related business logic: creation, lookup, listing, update, and
delete, including notifications for new comments.
"""

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.comment import Comment
from app.model.post import Post
from app.model.user import User
from app.model.notification import Notification
from app.schema.comment import CommentCreateRequest, CommentUpdateRequest

logger = logging.getLogger(__name__)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Service-level exceptions
# ---------------------------------------------------------------------------

class CommentServiceError(Exception):
    """Base exception for comment service failures."""


class CommentNotFoundError(CommentServiceError):
    """Raised when a requested comment does not exist."""


class UnauthorizedCommentAccessError(CommentServiceError):
    """Raised when a user attempts to modify a comment they do not own."""


class PostNotFoundError(CommentServiceError):
    """Raised when the post a comment operation targets does not exist."""


# ---------------------------------------------------------------------------
# Pagination helper
# ---------------------------------------------------------------------------

def _normalize_pagination(page: int, page_size: int) -> tuple[int, int]:
    safe_page = page if page >= 1 else 1
    safe_page_size = page_size if page_size >= 1 else DEFAULT_PAGE_SIZE
    safe_page_size = min(safe_page_size, MAX_PAGE_SIZE)
    return safe_page, safe_page_size


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

async def _ensure_post_exists(db: AsyncSession, post_id: UUID) -> None:
    result = await db.execute(
        select(Post.id).where(Post.id == post_id)
    )

    if result.scalar_one_or_none() is None:
        raise PostNotFoundError("Post not found.")


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

async def create_comment(
    db: AsyncSession,
    post_id: UUID,
    user: User,
    data: CommentCreateRequest,
) -> Comment:
    """
    Creates a comment and notifies the post owner.
    No notification is created when users comment on their own posts.
    """

    await _ensure_post_exists(db, post_id)

    post_result = await db.execute(
        select(Post).where(Post.id == post_id)
    )
    post = post_result.scalar_one()

    comment = Comment(
        post_id=post_id,
        user_id=user.id,
        content=data.content,
    )

    try:
        db.add(comment)
        await db.flush()

        if post.user_id != user.id:
            notification = Notification(
                user_id=post.user_id,
                actor_user_id=user.id,
                post_id=post.id,
                type="comment",
                title="New comment",
                message=f"{user.username} commented on your post.",
            )
            db.add(notification)

        # Save comment and notification in the same transaction.
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()
        logger.exception(
            "Database error while creating comment for post_id=%s",
            post_id,
        )
        raise

    await db.refresh(comment)

    result = await db.execute(
        select(Comment)
        .options(selectinload(Comment.author))
        .where(Comment.id == comment.id)
    )

    return result.scalar_one()


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

async def get_comment_by_id(
    db: AsyncSession,
    comment_id: UUID,
) -> Comment:

    result = await db.execute(
        select(Comment)
        .options(selectinload(Comment.author))
        .where(Comment.id == comment_id)
    )

    comment = result.scalar_one_or_none()

    if comment is None:
        raise CommentNotFoundError("Comment not found.")

    return comment


async def get_post_comments(
    db: AsyncSession,
    post_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[Comment], int]:

    await _ensure_post_exists(db, post_id)

    page, page_size = _normalize_pagination(page, page_size)
    offset = (page - 1) * page_size

    base_filter = Comment.post_id == post_id

    count_result = await db.execute(
        select(func.count())
        .select_from(Comment)
        .where(base_filter)
    )

    total = count_result.scalar_one()

    result = await db.execute(
        select(Comment)
        .options(selectinload(Comment.author))
        .where(base_filter)
        .order_by(
            Comment.created_at.desc(),
            Comment.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    comments = list(result.scalars().all())

    return comments, total


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

async def update_comment(
    db: AsyncSession,
    comment_id: UUID,
    user: User,
    data: CommentUpdateRequest,
) -> Comment:

    comment = await get_comment_by_id(db, comment_id)

    if comment.user_id != user.id:
        raise UnauthorizedCommentAccessError(
            "You do not have permission to edit this comment."
        )

    comment.content = data.content

    try:
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        logger.exception(
            "Database error while updating comment_id=%s",
            comment_id,
        )
        raise

    await db.refresh(comment)

    result = await db.execute(
        select(Comment)
        .options(selectinload(Comment.author))
        .where(Comment.id == comment.id)
    )

    return result.scalar_one()


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

async def delete_comment(
    db: AsyncSession,
    comment_id: UUID,
    user: User,
) -> None:

    comment = await get_comment_by_id(db, comment_id)

    if comment.user_id != user.id:
        raise UnauthorizedCommentAccessError(
            "You do not have permission to delete this comment."
        )

    try:
        await db.delete(comment)
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()
        logger.exception(
            "Database error while deleting comment_id=%s",
            comment_id,
        )
        raise
