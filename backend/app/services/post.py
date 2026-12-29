"""
Vibely Backend - Post Service

Post-related business logic: creation, lookup, feed/listing, update,
archive, and delete.

No FastAPI routes, authentication, media-upload, like/comment logic,
or unrelated business logic. Routes call into this module and stay thin.
"""

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.model.follow import Follow
from app.model.post import Post
from app.model.user import User
from app.schema.post import CreatePostRequest, UpdatePostRequest


logger = logging.getLogger(__name__)


DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Service-level exceptions
# ---------------------------------------------------------------------------

class PostServiceError(Exception):
    """Base exception for post service failures."""


class PostNotFoundError(PostServiceError):
    """Raised when a requested post does not exist or is not available."""


class UnauthorizedPostAccessError(PostServiceError):
    """Raised when a user attempts to modify a post they do not own."""


# ---------------------------------------------------------------------------
# Pagination helper
# ---------------------------------------------------------------------------

def _normalize_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    """
    Normalize pagination values to safe bounds.

    Page values below 1 become 1.
    Page sizes below 1 use DEFAULT_PAGE_SIZE.
    Page sizes above MAX_PAGE_SIZE are capped.
    """

    safe_page = page if page >= 1 else 1

    safe_page_size = (
        page_size
        if page_size >= 1
        else DEFAULT_PAGE_SIZE
    )

    safe_page_size = min(
        safe_page_size,
        MAX_PAGE_SIZE,
    )

    return safe_page, safe_page_size


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

async def create_post(
    db: AsyncSession,
    user: User,
    data: CreatePostRequest,
) -> Post:
    """
    Create a new post for the authenticated user.

    The user_id always comes from the authenticated User object and
    is never accepted from the request body.
    """

    post = Post(
        user_id=user.id,
        caption=data.caption,
        media_url=data.media_url,
        media_type=data.media_type,
    )

    try:
        db.add(post)
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()

        logger.error(
            "Database error while creating post for user_id=%s",
            user.id,
        )

        raise

    # Reload the post with its author relationship eagerly loaded.
    result = await db.execute(
        select(Post)
        .options(selectinload(Post.author))
        .where(Post.id == post.id)
    )

    return result.scalar_one()


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------

async def get_post_by_id(
    db: AsyncSession,
    post_id: UUID,
    include_archived: bool = False,
) -> Post:
    """
    Fetch a post by UUID.

    By default archived posts are excluded.

    Raises:
        PostNotFoundError:
            If the post does not exist or is excluded because it is
            archived.
    """

    stmt = (
        select(Post)
        .join(User, Post.user_id == User.id)
        .options(selectinload(Post.author))
        .where(
            Post.id == post_id,
            User.is_active.is_(True),
        )
    )

    if not include_archived:
        stmt = stmt.where(
            Post.is_archived.is_(False)
        )

    result = await db.execute(stmt)

    post = result.scalar_one_or_none()

    if post is None:
        raise PostNotFoundError("Post not found.")

    return post


# ---------------------------------------------------------------------------
# User posts
# ---------------------------------------------------------------------------

async def get_user_posts(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    include_archived: bool = False,
) -> tuple[list[Post], int]:
    """
    Return a paginated list of posts created by a specific user.

    Archived posts are excluded by default.
    """

    page, page_size = _normalize_pagination(
        page,
        page_size,
    )

    offset = (page - 1) * page_size

    post_filter = (
        (Post.user_id == user_id)
        & User.is_active.is_(True)
    )

    if not include_archived:
        post_filter = (
            post_filter
            & Post.is_archived.is_(False)
        )

    # Total count
    count_result = await db.execute(
        select(func.count())
        .select_from(Post)
        .join(User, Post.user_id == User.id)
        .where(post_filter)
    )

    total = count_result.scalar_one()

    # Paginated posts
    result = await db.execute(
        select(Post)
        .join(User, Post.user_id == User.id)
        .options(selectinload(Post.author))
        .where(post_filter)
        .order_by(
            Post.created_at.desc(),
            Post.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    posts = list(result.scalars().all())

    return posts, total


# ---------------------------------------------------------------------------
# Feed
# ---------------------------------------------------------------------------

async def get_feed_posts(
    db: AsyncSession,
    user_id: UUID,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[Post], int]:
    """
    Return a paginated feed containing:
    - posts created by users followed by the authenticated user
    - the authenticated user's own posts

    Archived posts are excluded.
    Results are ordered newest first.
    """

    page, page_size = _normalize_pagination(
        page,
        page_size,
    )

    offset = (page - 1) * page_size

    following_subquery = (
        select(Follow.following_id)
        .where(Follow.follower_id == user_id)
    )

    feed_filter = (
        Post.is_archived.is_(False)
        & User.is_active.is_(True)
        & (
            Post.user_id.in_(following_subquery)
            | (Post.user_id == user_id)
        )
    )

    # Total count
    count_result = await db.execute(
        select(func.count())
        .select_from(Post)
        .join(User, Post.user_id == User.id)
        .where(feed_filter)
    )

    total = count_result.scalar_one()

    # Feed posts
    result = await db.execute(
        select(Post)
        .join(User, Post.user_id == User.id)
        .options(selectinload(Post.author))
        .where(feed_filter)
        .order_by(
            Post.created_at.desc(),
            Post.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    posts = list(result.scalars().all())

    return posts, total


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

async def update_post(
    db: AsyncSession,
    post: Post,
    data: UpdatePostRequest,
) -> Post:
    """
    Apply a partial update to an existing Post.

    Only fields supplied in the request are changed.

    Ownership must be checked by the caller. For normal user operations,
    use update_post_for_user().
    """

    update_fields = data.model_dump(
        exclude_unset=True,
    )

    if "caption" in update_fields:
        post.caption = update_fields["caption"]

    if "media_url" in update_fields:
        post.media_url = update_fields["media_url"]

    if "media_type" in update_fields:
        post.media_type = update_fields["media_type"]

    if "is_archived" in update_fields:
        post.is_archived = update_fields["is_archived"]

    try:
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()

        logger.error(
            "Database error while updating post_id=%s",
            post.id,
        )

        raise

    # Reload with author relationship for PostResponse serialization.
    result = await db.execute(
        select(Post)
        .options(selectinload(Post.author))
        .where(Post.id == post.id)
    )

    return result.scalar_one()


async def update_post_for_user(
    db: AsyncSession,
    post_id: UUID,
    user: User,
    data: UpdatePostRequest,
) -> Post:
    """
    Update a post after verifying that the authenticated user owns it.

    Raises:
        PostNotFoundError:
            If the post does not exist.

        UnauthorizedPostAccessError:
            If the authenticated user is not the post owner.
    """

    post = await get_post_by_id(
        db,
        post_id,
        include_archived=True,
    )

    if post.user_id != user.id:
        raise UnauthorizedPostAccessError(
            "You do not have permission to modify this post."
        )

    return await update_post(
        db,
        post,
        data,
    )


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------

async def archive_post(
    db: AsyncSession,
    post_id: UUID,
    user: User,
) -> Post:
    """
    Archive a post after verifying ownership.

    Raises:
        PostNotFoundError:
            If the post does not exist.

        UnauthorizedPostAccessError:
            If the authenticated user does not own the post.
    """

    post = await get_post_by_id(
        db,
        post_id,
        include_archived=True,
    )

    if post.user_id != user.id:
        raise UnauthorizedPostAccessError(
            "You do not have permission to archive this post."
        )

    post.is_archived = True

    try:
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()

        logger.error(
            "Database error while archiving post_id=%s",
            post.id,
        )

        raise

    # Reload with author relationship.
    result = await db.execute(
        select(Post)
        .options(selectinload(Post.author))
        .where(Post.id == post.id)
    )

    return result.scalar_one()


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

async def delete_post(
    db: AsyncSession,
    post_id: UUID,
    user: User,
) -> None:
    """
    Permanently delete a post after verifying ownership.

    Raises:
        PostNotFoundError:
            If the post does not exist.

        UnauthorizedPostAccessError:
            If the authenticated user does not own the post.
    """

    post = await get_post_by_id(
        db,
        post_id,
        include_archived=True,
    )

    if post.user_id != user.id:
        raise UnauthorizedPostAccessError(
            "You do not have permission to delete this post."
        )

    try:
        await db.delete(post)
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()

        logger.error(
            "Database error while deleting post_id=%s",
            post_id,
        )

        raise