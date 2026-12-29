from __future__ import annotations

"""
backend/app/routes/notification.py

Thin FastAPI route layer for notification endpoints.

All business logic lives in `app.services.notification`. This module
only:
    - declares routes and their HTTP semantics,
    - resolves dependencies (DB session, authenticated user),
    - translates service-layer exceptions into HTTP responses,
    - shapes request/response data via existing Pydantic schemas.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.model.notification import Notification
from app.model.user import User
from app.schema.notification import NotificationListResponse, NotificationResponse

# IMPORTANT:
# Actual service module in the project is notification.py
from app.services import notification as notification_service

from app.services.notification import (
    NotificationNotFoundError,
    NotificationServiceError,
    UnauthorizedNotificationAccessError,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


# --------------------------------------------------------------------------
# NOTE ON ROUTE ORDER
# --------------------------------------------------------------------------
# Static paths (`/me`, `/read-all`) are declared before the dynamic
# `/{notification_id}` and `/{notification_id}/read` paths so FastAPI
# matches them correctly rather than trying to parse "me" or "read-all" as
# a notification UUID.


@router.get(
    "/me",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the authenticated user's paginated notifications",
)
async def get_my_notifications(
    page: int = Query(
        1,
        ge=1,
        description="1-indexed page number.",
    ),
    page_size: int = Query(
        20,
        ge=1,
        le=100,
        description="Items per page (max 100).",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    """Return a paginated list of the authenticated user's notifications."""

    try:
        notifications, total, unread_count = (
            await notification_service.get_user_notifications(
                db,
                current_user.id,
                page=page,
                page_size=page_size,
            )
        )

    except NotificationServiceError as exc:
        logger.exception(
            "Failed to fetch notifications: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch notifications.",
        ) from exc

    return NotificationListResponse(
        notifications=notifications,
        total=total,
        page=page,
        page_size=page_size,
        unread_count=unread_count,
    )


@router.patch(
    "/read-all",
    status_code=status.HTTP_200_OK,
    summary="Mark all of the authenticated user's notifications as read",
)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """
    Mark all unread notifications belonging to the authenticated user as
    read.

    Returns the number of notifications that were updated.
    """

    try:
        updated_count = (
            await notification_service.mark_all_notifications_read(
                db,
                current_user.id,
            )
        )

    except NotificationServiceError as exc:
        logger.exception(
            "Failed to mark all notifications read: user_id=%s",
            current_user.id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to mark notifications as read.",
        ) from exc

    return {"updated_count": updated_count}


@router.get(
    "/{notification_id}",
    response_model=NotificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single notification by ID",
)
async def get_notification_by_id(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Notification:
    """
    Return a single notification belonging to the authenticated user.

    Ownership is enforced by the service.
    """

    try:
        return await notification_service.get_notification_by_id(
            db,
            notification_id,
            current_user.id,
        )

    except NotificationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        ) from exc

    except UnauthorizedNotificationAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this notification.",
        ) from exc

    except NotificationServiceError as exc:
        logger.exception(
            "Failed to fetch notification: notification_id=%s",
            notification_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to fetch notification.",
        ) from exc


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark a single notification as read",
)
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Notification:
    """
    Mark a single notification as read.

    Only the authenticated recipient can mark their own notification as
    read.
    """

    try:
        return await notification_service.mark_notification_read(
            db,
            notification_id,
            current_user.id,
        )

    except NotificationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        ) from exc

    except UnauthorizedNotificationAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to modify this notification.",
        ) from exc

    except NotificationServiceError as exc:
        logger.exception(
            "Failed to mark notification read: notification_id=%s",
            notification_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to mark notification as read.",
        ) from exc


@router.delete(
    "/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a notification",
)
async def delete_notification(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Permanently delete a notification.

    Only the authenticated recipient can delete their own notification.
    """

    try:
        await notification_service.delete_notification(
            db,
            notification_id,
            current_user.id,
        )

    except NotificationNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        ) from exc

    except UnauthorizedNotificationAccessError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this notification.",
        ) from exc

    except NotificationServiceError as exc:
        logger.exception(
            "Failed to delete notification: notification_id=%s",
            notification_id,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete notification.",
        ) from exc