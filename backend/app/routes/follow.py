
from __future__ import annotations

"""
backend/app/routes/follow.py

Thin FastAPI route layer for follow/unfollow endpoints.

All business logic lives in app.services.follow.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.follow import Follow
from app.model.user import User

from app.schema.follow import (
    FollowCreateRequest,
    FollowListResponse,
    FollowResponse,
    FollowerListResponse,
)

from app.services import follow as follow_service
from app.services.follow import (
    AlreadyFollowingError,
    CannotFollowSelfError,
    FollowNotFoundError,
    FollowServiceError,
    UserNotFoundError,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/follows",
    tags=["Follows"],
)


# ---------------------------------------------------------------------------
# Follow User
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=FollowResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Follow another user",
)
async def follow_user(
    data: FollowCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Follow:
    """
    Create a follow relationship from the authenticated user
    to the target user.
    """

    try:
        return await follow_service.follow_user(
            db,
            current_user,
            data,
        )

    except CannotFollowSelfError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot follow yourself.",
        ) from exc

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except AlreadyFollowingError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already following this user.",
        ) from exc

    except FollowServiceError as exc:
        logger.exception(
            "Failed to create follow: follower_id=%s following_id=%s",
            current_user.id,
            data.following_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process follow request.",
        ) from exc


# ---------------------------------------------------------------------------
# Followers
# ---------------------------------------------------------------------------

@router.get(
    "/user/{user_id}/followers",
    response_model=FollowerListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a user's followers",
)
async def get_followers(
    user_id: UUID,
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page (maximum 100).",
    ),
    db: AsyncSession = Depends(get_db),
) -> FollowerListResponse:
    """
    Return a paginated list of users following a given user.
    """

    try:
        followers, total = await follow_service.get_followers(
            db,
            user_id,
            page=page,
            page_size=page_size,
        )

        return FollowerListResponse(
            followers=followers,
            total=total,
            page=page,
            page_size=page_size,
        )

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except FollowServiceError as exc:
        logger.exception(
            "Failed to fetch followers: user_id=%s",
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch followers.",
        ) from exc


# ---------------------------------------------------------------------------
# Following
# ---------------------------------------------------------------------------

@router.get(
    "/user/{user_id}/following",
    response_model=FollowListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get users a user is following",
)
async def get_following(
    user_id: UUID,
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page (maximum 100).",
    ),
    db: AsyncSession = Depends(get_db),
) -> FollowListResponse:
    """
    Return a paginated list of users that a user is following.
    """

    try:
        following, total = await follow_service.get_following(
            db,
            user_id,
            page=page,
            page_size=page_size,
        )

        return FollowListResponse(
            following=following,
            total=total,
            page=page,
            page_size=page_size,
        )

    except UserNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        ) from exc

    except FollowServiceError as exc:
        logger.exception(
            "Failed to fetch following: user_id=%s",
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch following.",
        ) from exc


# ---------------------------------------------------------------------------
# Check Follow Status
# ---------------------------------------------------------------------------

@router.get(
    "/{following_id}/me",
    response_model=FollowResponse,
    status_code=status.HTTP_200_OK,
    summary="Check whether the authenticated user follows another user",
)
async def get_my_follow_status(
    following_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Follow:
    """
    Return the authenticated user's follow relationship toward
    the target user.

    Returns 404 when the relationship does not exist.
    """

    try:
        follow = await follow_service.get_follow(
            db,
            follower_id=current_user.id,
            following_id=following_id,
        )

        if follow is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Follow relationship not found.",
            )

        return follow

    except FollowServiceError as exc:
        logger.exception(
            "Failed to check follow status: "
            "follower_id=%s following_id=%s",
            current_user.id,
            following_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to check follow status.",
        ) from exc


# ---------------------------------------------------------------------------
# Unfollow User
# ---------------------------------------------------------------------------

@router.delete(
    "/{following_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Unfollow a user",
)
async def unfollow_user(
    following_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Remove the authenticated user's follow relationship
    toward the target user.
    """

    try:
        await follow_service.unfollow_user(
            db,
            following_id,
            current_user,
        )

    except FollowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Follow relationship not found.",
        ) from exc

    except FollowServiceError as exc:
        logger.exception(
            "Failed to unfollow: follower_id=%s following_id=%s",
            current_user.id,
            following_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process unfollow request.",
        ) from exc
