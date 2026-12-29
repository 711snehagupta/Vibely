
from __future__ import annotations

"""
backend/app/routes/comment.py

Thin FastAPI route layer for comment-related endpoints.

All business logic lives in app.services.comment. This module only:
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
from app.model.comment import Comment
from app.model.user import User

from app.schema.comment import (
    CommentCreateRequest,
    CommentListResponse,
    CommentResponse,
    CommentUpdateRequest,
)

from app.services import comment as comment_service
from app.services.comment import (
    CommentNotFoundError,
    CommentServiceError,
    PostNotFoundError,
)

# ---------------------------------------------------------------------------
# Ownership Exception Compatibility
# ---------------------------------------------------------------------------

try:
    from app.services.comment import CommentAccessDeniedError
except ImportError:
    from app.services.comment import (
        UnauthorizedCommentAccessError as CommentAccessDeniedError,
    )


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/comments",
    tags=["Comments"],
)


# ---------------------------------------------------------------------------
# CREATE COMMENT
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new comment",
)
async def create_comment(
    data: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Comment:
    """
    Create a new comment authored by the authenticated user.

    The author is always taken from the authenticated user.
    The post ID is received from the validated request schema.
    """

    try:
        return await comment_service.create_comment(
            db=db,
            post_id=data.post_id,
            user=current_user,
            data=data,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except CommentServiceError as exc:
        logger.exception(
            "Comment service error while creating comment: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create comment.",
        ) from exc


# ---------------------------------------------------------------------------
# GET COMMENTS FOR POST
# IMPORTANT: This route is declared before /{comment_id}.
# ---------------------------------------------------------------------------

@router.get(
    "/post/{post_id}",
    response_model=CommentListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get comments for a post",
)
async def get_post_comments(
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
        description="Number of comments per page.",
    ),
    db: AsyncSession = Depends(get_db),
) -> CommentListResponse:
    """Return a paginated list of comments for a post."""

    try:
        comments, total = await comment_service.get_post_comments(
            db,
            post_id,
            page=page,
            page_size=page_size,
        )

        return CommentListResponse(
            comments=comments,
            total=total,
            page=page,
            page_size=page_size,
        )

    except PostNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except CommentServiceError as exc:
        logger.exception(
            "Comment service error while fetching post comments: post_id=%s",
            post_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch comments.",
        ) from exc


# ---------------------------------------------------------------------------
# GET SINGLE COMMENT
# ---------------------------------------------------------------------------

@router.get(
    "/{comment_id}",
    response_model=CommentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a comment by ID",
)
async def get_comment_by_id(
    comment_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> Comment:
    """Return a single comment by UUID."""

    try:
        return await comment_service.get_comment_by_id(
            db,
            comment_id,
        )

    except CommentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found.",
        ) from exc

    except CommentServiceError as exc:
        logger.exception(
            "Comment service error while fetching comment: comment_id=%s",
            comment_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch comment.",
        ) from exc


# ---------------------------------------------------------------------------
# UPDATE COMMENT
# ---------------------------------------------------------------------------

@router.patch(
    "/{comment_id}",
    response_model=CommentResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a comment",
)
async def update_comment(
    comment_id: UUID,
    data: CommentUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Comment:
    """Update the authenticated user's own comment."""

    try:
        return await comment_service.update_comment(
            db,
            comment_id,
            current_user,
            data,
        )

    except CommentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found.",
        ) from exc

    except CommentAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to update this comment.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except CommentServiceError as exc:
        logger.exception(
            "Comment service error while updating comment: "
            "comment_id=%s user_id=%s",
            comment_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update comment.",
        ) from exc


# ---------------------------------------------------------------------------
# DELETE COMMENT
# ---------------------------------------------------------------------------

@router.delete(
    "/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a comment",
)
async def delete_comment(
    comment_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete the authenticated user's own comment."""

    try:
        await comment_service.delete_comment(
            db,
            comment_id,
            current_user,
        )

    except CommentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found.",
        ) from exc

    except CommentAccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this comment.",
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except CommentServiceError as exc:
        logger.exception(
            "Comment service error while deleting comment: "
            "comment_id=%s user_id=%s",
            comment_id,
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete comment.",
        ) from exc
