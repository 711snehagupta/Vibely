"""
Vibely Backend - User Routes

Thin FastAPI route layer for user-related endpoints.

Responsibilities:
    - Declare user-related API routes.
    - Resolve database and authentication dependencies.
    - Call the existing user service functions.
    - Translate service-layer exceptions into HTTP responses.
    - Use existing Pydantic request/response schemas.

Business logic belongs in app.services.user.
"""

from __future__ import annotations

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.user import User
from app.schema.user import (
    UserListResponse,
    UserPublicResponse,
    UserUpdateRequest,
)
from app.services import user as user_service
from app.services.user import (
    UserNotFoundError,
    UserServiceError,
    UsernameAlreadyExistsError,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


# ---------------------------------------------------------------------------
# GET /users/me
# ---------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=UserPublicResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user's profile",
)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Return the profile of the currently authenticated user."""

    try:
        return await user_service.get_user_by_id(
            db=db,
            user_id=current_user.id,
        )

    except UserNotFoundError as exc:
        logger.info(
            "Authenticated user not found: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while fetching current user: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        ) from exc


# ---------------------------------------------------------------------------
# GET /users/search
# Keep this before /{user_id}
# ---------------------------------------------------------------------------

@router.get(
    "/search",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="Search users",
)
async def search_users(
    q: str = Query(
        ...,
        min_length=1,
        description="Search by username or name.",
    ),
    page: int = Query(
        1,
        ge=1,
        description="Page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Number of users per page.",
    ),
    db: AsyncSession = Depends(get_db),
) -> UserListResponse:
    """Search users by username or name."""

    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Search query 'q' must not be empty.",
        )

    try:
        users, total = await user_service.search_users(
            db=db,
            query=query,
            page=page,
            page_size=page_size,
        )

        return UserListResponse(
            users=users,
            total=total,
        )

    except UserServiceError as exc:
        logger.exception(
            "User service error while searching users."
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to search users.",
        ) from exc


# ---------------------------------------------------------------------------
# GET /users/username/{username}
# Keep this before /{user_id}
# ---------------------------------------------------------------------------

@router.get(
    "/username/{username}",
    response_model=UserPublicResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user by username",
)
async def get_user_by_username(
    username: str,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Return a public user profile by username."""

    normalized_username = username.strip()

    if not normalized_username:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must not be empty.",
        )

    try:
        user = await user_service.get_user_by_username(
            db=db,
            username=normalized_username,
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        return user

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while fetching username."
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        ) from exc


# ---------------------------------------------------------------------------
# GET /users
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List users",
)
async def list_users(
    page: int = Query(
        1,
        ge=1,
        description="Page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Number of users per page.",
    ),
    db: AsyncSession = Depends(get_db),
) -> UserListResponse:
    """Return a paginated list of users."""

    try:
        users, total = await user_service.get_users(
            db=db,
            page=page,
            page_size=page_size,
        )

        return UserListResponse(
            users=users,
            total=total,
        )

    except UserServiceError as exc:
        logger.exception(
            "User service error while listing users."
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch users.",
        ) from exc


# ---------------------------------------------------------------------------
# GET /users/{user_id}
# Keep this after /me, /search and /username/{username}
# ---------------------------------------------------------------------------

@router.get(
    "/{user_id}",
    response_model=UserPublicResponse,
    status_code=status.HTTP_200_OK,
    summary="Get user by ID",
)
async def get_user_by_id(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Return a public user profile by UUID."""

    try:
        return await user_service.get_user_by_id(
            db=db,
            user_id=user_id,
        )

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while fetching user: user_id=%s",
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error.",
        ) from exc


# ---------------------------------------------------------------------------
# PATCH /users/me
# ---------------------------------------------------------------------------

@router.patch(
    "/me",
    response_model=UserPublicResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user's profile",
)
async def update_my_profile(
    data: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Update the authenticated user's own profile."""

    try:
        return await user_service.update_user_profile(
            db=db,
            user=current_user,
            data=data,
        )

    except UserNotFoundError as exc:
        logger.info(
            "Profile update target not found: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except UsernameAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already exists.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while updating profile: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# POST /users/me/deactivate
# ---------------------------------------------------------------------------

@router.post(
    "/me/deactivate",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Temporarily deactivate authenticated user's account",
)
async def deactivate_my_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    Temporarily deactivate the authenticated user's account.

    The account and its data are retained. The client should clear its
    local access token and return the user to the login screen.
    """

    try:
        await user_service.deactivate_user_account(
            db=db,
            user=current_user,
        )

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except SQLAlchemyError as exc:
        logger.exception(
            "Failed to deactivate account: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to deactivate account.",
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while deactivating account: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to deactivate account.",
        ) from exc


# ---------------------------------------------------------------------------
# DELETE /users/me
# ---------------------------------------------------------------------------

@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete authenticated user's account",
)
async def permanently_delete_my_account(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """
    Permanently delete the authenticated user's account and dependent data.

    This operation is irreversible. The frontend should obtain explicit
    confirmation from the user before calling this endpoint.
    """

    try:
        await user_service.permanently_delete_user_account(
            db=db,
            user=current_user,
        )

        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except SQLAlchemyError as exc:
        logger.exception(
            "Failed to permanently delete account: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete account.",
        ) from exc

    except UserServiceError as exc:
        logger.exception(
            "User service error while deleting account: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete account.",
        ) from exc
