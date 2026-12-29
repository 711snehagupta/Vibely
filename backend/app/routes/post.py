from __future__ import annotations

"""
backend/app/routes/post.py

Thin FastAPI route layer for post-related endpoints.

All business logic lives in `app.services.post`. This module only:

    - declares routes and their HTTP semantics,
    - resolves dependencies (DB session, authenticated user),
    - translates service-layer exceptions into HTTP responses,
    - shapes request/response data via existing Pydantic schemas.

No business logic is implemented here.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.post import Post
from app.model.user import User

from app.schema.post import (
    CreatePostRequest,
    PostListResponse,
    PostResponse,
    UpdatePostRequest,
)

from app.services import post as post_service

from app.services.post import (
    PostNotFoundError,
    UnauthorizedPostAccessError,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/posts",
    tags=["Posts"],
)


# ---------------------------------------------------------------------------
# CREATE POST
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=PostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new post",
)
async def create_post(
    data: CreatePostRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Post:
    """
    Create a new post for the authenticated user.

    The post owner is always taken from the authenticated user.
    """

    try:
        return await post_service.create_post(
            db,
            current_user,
            data,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# GET FEED
# IMPORTANT: Must be declared before /{post_id}
# ---------------------------------------------------------------------------

@router.get(
    "/feed",
    response_model=PostListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user's feed",
)
async def get_feed_posts(
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page.",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PostListResponse:
    """
    Return a paginated feed for the authenticated user.
    """

    try:
        posts, total = await post_service.get_feed_posts(
            db,
            current_user.id,
            page=page,
            page_size=page_size,
        )

        return PostListResponse(
            posts=posts,
            total=total,
            page=page,
            page_size=page_size,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# GET USER POSTS
# IMPORTANT: Must be declared before /{post_id}
# ---------------------------------------------------------------------------

@router.get(
    "/user/{user_id}",
    response_model=PostListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a user's posts",
)
async def get_user_posts(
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
        description="Items per page.",
    ),
    db: AsyncSession = Depends(get_db),
) -> PostListResponse:
    """
    Return a paginated list of posts created by a user.
    """

    try:
        posts, total = await post_service.get_user_posts(
            db,
            user_id,
            page=page,
            page_size=page_size,
        )

        return PostListResponse(
            posts=posts,
            total=total,
            page=page,
            page_size=page_size,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or posts not found.",
        ) from exc


# ---------------------------------------------------------------------------
# GET SINGLE POST
# ---------------------------------------------------------------------------

@router.get(
    "/{post_id}",
    response_model=PostResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a post by ID",
)
async def get_post_by_id(
    post_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Post:
    """
    Return a single post by UUID.
    """

    try:
        return await post_service.get_post_by_id(
            db,
            post_id,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc


# ---------------------------------------------------------------------------
# UPDATE POST
# ---------------------------------------------------------------------------

@router.patch(
    "/{post_id}",
    response_model=PostResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a post",
)
async def update_post(
    post_id: UUID,
    data: UpdatePostRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Post:
    """
    Update an authenticated user's own post.
    """

    try:
        return await post_service.update_post_for_user(
            db,
            post_id,
            current_user,
            data,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except UnauthorizedPostAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update this post.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# ARCHIVE POST
# ---------------------------------------------------------------------------

@router.post(
    "/{post_id}/archive",
    response_model=PostResponse,
    status_code=status.HTTP_200_OK,
    summary="Archive a post",
)
async def archive_post(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Post:
    """
    Archive an authenticated user's own post.
    """

    try:
        return await post_service.archive_post(
            db,
            post_id,
            current_user,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except UnauthorizedPostAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to archive this post.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# DELETE POST
# ---------------------------------------------------------------------------

@router.delete(
    "/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a post",
)
async def delete_post(
    post_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Permanently delete an authenticated user's own post.
    """

    try:
        await post_service.delete_post(
            db,
            post_id,
            current_user,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except UnauthorizedPostAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this post.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc