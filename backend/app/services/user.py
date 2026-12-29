"""
Vibely Backend - User Service

User-related business logic: lookup, pagination, profile updates, and
search.

No FastAPI routes, no SQLAlchemy model definitions, no password hashing,
and no authentication logic. Authentication belongs to auth_service.py
and utils/security.py. Routes should call into this service layer and
remain thin.
"""

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.model.user import User
from app.schema.user import UserUpdateRequest


logger = logging.getLogger(__name__)


DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# ---------------------------------------------------------------------------
# Service-level exceptions
# ---------------------------------------------------------------------------

class UserServiceError(Exception):
    """Base exception for user service failures."""


class UserNotFoundError(UserServiceError):
    """Raised when a requested user does not exist."""


class UsernameAlreadyExistsError(UserServiceError):
    """Raised when a username is already used by another user."""


# ---------------------------------------------------------------------------
# Pagination helper
# ---------------------------------------------------------------------------

def _normalize_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    """
    Normalize pagination values to safe bounds.

    Page numbers below 1 are changed to 1.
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
# Search helper
# ---------------------------------------------------------------------------

def _escape_ilike_value(value: str) -> str:
    """
    Escape SQL LIKE/ILIKE wildcard characters so user input is treated
    as literal text rather than as wildcard patterns.
    """

    return (
        value
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

async def get_user_by_id(
    db: AsyncSession,
    user_id: UUID,
) -> User:
    """
    Fetch an active user by UUID.

    Raises:
        UserNotFoundError:
            If no active user exists with the provided UUID.
    """

    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active.is_(True),
        )
    )

    user = result.scalar_one_or_none()

    if user is None:
        raise UserNotFoundError("User not found.")

    return user


async def get_user_by_username(
    db: AsyncSession,
    username: str,
) -> User | None:
    """
    Fetch an active user by exact username.

    Returns:
        User | None:
            The matching active user, or None if no active user exists.
    """

    result = await db.execute(
        select(User).where(
            User.username == username,
            User.is_active.is_(True),
        )
    )

    return result.scalar_one_or_none()


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------

async def get_users(
    db: AsyncSession,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[User], int]:
    """
    Return a paginated list of active users and the total count.

    Results are ordered newest-first with UUID as a stable secondary
    ordering field.
    """

    page, page_size = _normalize_pagination(
        page,
        page_size,
    )

    offset = (page - 1) * page_size

    active_filter = User.is_active.is_(True)

    # Total count
    count_result = await db.execute(
        select(func.count())
        .select_from(User)
        .where(active_filter)
    )

    total = count_result.scalar_one()

    # Paginated users
    result = await db.execute(
        select(User)
        .where(active_filter)
        .order_by(
            User.created_at.desc(),
            User.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    users = list(result.scalars().all())

    return users, total


# ---------------------------------------------------------------------------
# Profile updates
# ---------------------------------------------------------------------------

async def update_user_profile(
    db: AsyncSession,
    user: User,
    data: UserUpdateRequest,
) -> User:
    """
    Apply a partial profile update to an existing user.

    Allowed fields:
        - username
        - full_name
        - bio
        - profile_picture

    Fields such as id, email, password_hash, is_verified, is_active,
    created_at, and updated_at are never modified here.

    Raises:
        UsernameAlreadyExistsError:
            If the requested username belongs to another user.
    """

    update_fields = data.model_dump(
        exclude_unset=True,
    )

    # Username update
    if (
        "username" in update_fields
        and update_fields["username"] != user.username
    ):
        new_username = update_fields["username"]

        existing_user = await get_user_by_username(
            db,
            new_username,
        )

        if (
            existing_user is not None
            and existing_user.id != user.id
        ):
            raise UsernameAlreadyExistsError(
                "This username is already taken."
            )

        user.username = new_username

    # Profile fields
    if "full_name" in update_fields:
        user.full_name = update_fields["full_name"]

    if "bio" in update_fields:
        user.bio = update_fields["bio"]

    if "profile_picture" in update_fields:
        user.profile_picture = update_fields["profile_picture"]

    # Save changes
    try:
        await db.commit()

    except SQLAlchemyError:
        await db.rollback()

        logger.error(
            "Database error while updating profile for user_id=%s",
            user.id,
        )

        raise

    await db.refresh(user)

    return user


# ---------------------------------------------------------------------------
# Account deactivation and deletion
# ---------------------------------------------------------------------------

async def deactivate_user_account(
    db: AsyncSession,
    user: User,
) -> None:
    """
    Temporarily deactivate the authenticated user's account.

    The user row and associated content are retained. Public user/post
    queries exclude inactive accounts. The account can be reactivated
    later through the login flow after valid credentials are verified.

    Raises:
        SQLAlchemyError:
            If the database update fails.
    """

    try:
        user.is_active = False
        await db.commit()

        logger.info(
            "User account temporarily deactivated: user_id=%s",
            user.id,
        )

    except SQLAlchemyError:
        await db.rollback()

        logger.exception(
            "Database error while deactivating account: user_id=%s",
            user.id,
        )

        raise


async def permanently_delete_user_account(
    db: AsyncSession,
    user: User,
) -> None:
    """
    Permanently delete the authenticated user's account.

    The User model's configured ORM cascades remove dependent records
    such as posts, comments, likes, follows, saved posts, notifications,
    conversation memberships, and sent messages. Foreign keys configured
    with ON DELETE SET NULL (such as notification actor references) retain
    the related records while clearing the deleted user's reference.

    This operation is irreversible.

    Raises:
        SQLAlchemyError:
            If the database deletion fails.
    """

    user_id = user.id

    try:
        await db.delete(user)
        await db.commit()

        logger.info(
            "User account permanently deleted: user_id=%s",
            user_id,
        )

    except SQLAlchemyError:
        await db.rollback()

        logger.exception(
            "Database error while permanently deleting account: user_id=%s",
            user_id,
        )

        raise


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

async def search_users(
    db: AsyncSession,
    query: str,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> tuple[list[User], int]:
    """
    Search active users case-insensitively by username or full name.

    Search input is escaped so SQL LIKE/ILIKE wildcard characters are
    treated literally.

    Returns:
        tuple[list[User], int]:
            Matching users and the total number of matches.
    """

    page, page_size = _normalize_pagination(
        page,
        page_size,
    )

    offset = (page - 1) * page_size

    query = query.strip()

    # Empty search should not return every active user.
    if not query:
        return [], 0

    escaped_query = _escape_ilike_value(query)
    search_pattern = f"%{escaped_query}%"

    search_filter = (
        User.is_active.is_(True)
        & (
            User.username.ilike(
                search_pattern,
                escape="\\",
            )
            | User.full_name.ilike(
                search_pattern,
                escape="\\",
            )
        )
    )

    # Total search results
    count_result = await db.execute(
        select(func.count())
        .select_from(User)
        .where(search_filter)
    )

    total = count_result.scalar_one()

    # Paginated search results
    result = await db.execute(
        select(User)
        .where(search_filter)
        .order_by(
            User.created_at.desc(),
            User.id.desc(),
        )
        .offset(offset)
        .limit(page_size)
    )

    users = list(result.scalars().all())

    return users, total
