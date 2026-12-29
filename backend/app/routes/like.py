"""
backend/app/routes/like.py

Thin FastAPI route layer for like-related endpoints.

Business logic lives in app.services.like.

This module only:

    - defines HTTP routes,

    - resolves DB/auth dependencies,

    - translates service exceptions into HTTP responses,

    - returns existing Pydantic response schemas.

"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.like import Like
from app.model.user import User
from app.schema.like import (
    LikeCreateRequest,
    LikeListResponse,
    LikeResponse,
)

# Actual service file is app/services/like.py
from app.services import like as like_service
from app.services.like import (
    LikeAlreadyExistsError,
    LikeNotFoundError,
    LikeServiceError,
    PostNotFoundError,
)

router = APIRouter(
    prefix="/likes",
    tags=["Likes"],
)


# ---------------------------------------------------------------------------
# Create Like
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=LikeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Like a post",
)
async def create_like(
    data: LikeCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Like:
    """
    Create a like for the authenticated user.

    The user id is taken from the authenticated user, never from
    client-supplied request data.
    """

    try:
        return await like_service.create_like(
            db,
            current_user,
            data,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except LikeAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already liked this post.",
        ) from exc

    except LikeServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to like the post.",
        ) from exc


# ---------------------------------------------------------------------------
# Remove Like
# ---------------------------------------------------------------------------

@router.delete(
    "/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Unlike a post",
)
async def remove_like(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Remove the authenticated user's like from a post.
    """

    try:
        await like_service.remove_like(
            db,
            post_id,
            current_user,
        )

    except LikeNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You have not liked this post.",
        ) from exc

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except LikeServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to remove like.",
        ) from exc


# ---------------------------------------------------------------------------
# Check Current User Like
# ---------------------------------------------------------------------------

@router.get(
    "/{post_id}/me",
    response_model=LikeResponse,
    status_code=status.HTTP_200_OK,
    summary="Check whether the current user liked a post",
)
async def get_my_like(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Like:
    """
    Return the authenticated user's like for a post.

    Returns 404 when the user has not liked the post.
    """

    try:
        like = await like_service.get_like(
            db,
            post_id=post_id,
            user_id=current_user.id,
        )

        if like is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="You have not liked this post.",
            )

        return like

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except LikeServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to check like status.",
        ) from exc


# ---------------------------------------------------------------------------
# List Post Likes
# ---------------------------------------------------------------------------

@router.get(
    "/post/{post_id}",
    response_model=LikeListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get paginated likes for a post",
)
async def get_post_likes(
    post_id: UUID,
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Number of likes per page. Maximum 100.",
    ),
    db: AsyncSession = Depends(get_db),
) -> LikeListResponse:
    """
    Return a paginated list of users who liked a post.
    """

    try:
        likes, total = await like_service.get_post_likes(
            db,
            post_id,
            page=page,
            page_size=page_size,
        )

        return LikeListResponse(
            likes=likes,
            total=total,
            page=page,
            page_size=page_size,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except LikeServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch post likes.",
        ) from exc