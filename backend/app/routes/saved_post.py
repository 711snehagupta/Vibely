
from __future__ import annotations

"""
backend/app/routes/saved_post.py

Thin FastAPI route layer for saved-post (bookmark) endpoints.

All business logic lives in app.services.saved_post.

This module only:
    - declares routes,
    - resolves dependencies,
    - maps service exceptions to HTTP responses,
    - shapes request/response data with Pydantic schemas.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.saved_post import SavedPost
from app.model.user import User

from app.schema.saved_post import (
    SavedPostCreateRequest,
    SavedPostListResponse,
    SavedPostResponse,
)

from app.services import saved_post as saved_post_service

from app.services.saved_post import (
    PostNotFoundError,
    SavedPostAlreadyExistsError,
    SavedPostNotFoundError,
    SavedPostServiceError,
)


router = APIRouter(
    prefix="/saved-posts",
    tags=["Saved Posts"],
)


# ---------------------------------------------------------------------------
# Save Post
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=SavedPostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save (bookmark) a post",
)
async def save_post(
    data: SavedPostCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedPost:
    """
    Save a post for the authenticated user.
    """

    try:
        return await saved_post_service.save_post(
            db,
            current_user,
            data,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except SavedPostAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already saved this post.",
        ) from exc

    except SavedPostServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save post.",
        ) from exc


# ---------------------------------------------------------------------------
# Current User Saved Posts
# IMPORTANT: Must be declared before /{post_id}
# ---------------------------------------------------------------------------

@router.get(
    "/me",
    response_model=SavedPostListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated user's saved posts",
)
async def get_my_saved_posts(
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
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedPostListResponse:
    """
    Return a paginated list of posts saved by the authenticated user.
    """

    try:
        saved_posts, total = await saved_post_service.get_user_saved_posts(
            db,
            current_user.id,
            page=page,
            page_size=page_size,
        )

        return SavedPostListResponse(
            saved_posts=saved_posts,
            total=total,
            page=page,
            page_size=page_size,
        )

    except SavedPostServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch saved posts.",
        ) from exc


# ---------------------------------------------------------------------------
# Check Current User Saved Status
# ---------------------------------------------------------------------------

@router.get(
    "/{post_id}/me",
    response_model=SavedPostResponse,
    status_code=status.HTTP_200_OK,
    summary="Check whether the authenticated user saved a post",
)
async def get_my_saved_post(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SavedPost:
    """
    Return the authenticated user's saved-post record for a post.

    Returns 404 when the user has not saved the post.
    """

    try:
        saved_post = await saved_post_service.get_saved_post(
            db,
            post_id=post_id,
            user_id=current_user.id,
        )

        if saved_post is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="You have not saved this post.",
            )

        return saved_post

    except SavedPostServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to check saved-post status.",
        ) from exc


# ---------------------------------------------------------------------------
# Remove Saved Post
# ---------------------------------------------------------------------------

@router.delete(
    "/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a saved post",
)
async def unsave_post(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Remove the authenticated user's saved-post record.
    """

    try:
        await saved_post_service.unsave_post(
            db,
            post_id,
            current_user,
        )

    except SavedPostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You have not saved this post.",
        ) from exc

    except SavedPostServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to remove saved post.",
        ) from exc
