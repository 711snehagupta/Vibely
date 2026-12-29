from __future__ import annotations

"""
Vibely Backend - Dependencies

FastAPI dependencies for:
- Bearer JWT authentication on HTTP routes
- WebSocket JWT authentication
- resolving the current authenticated user

No database business logic or API routes belong here.
"""

import uuid

from fastapi import (
    Depends,
    HTTPException,
    WebSocket,
    WebSocketException,
    status,
)
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.connection import get_db
from app.model.user import User
from app.services import auth_service
from app.utils.security import (
    TokenError,
    decode_access_token,
)


# ---------------------------------------------------------------------------
# HTTP Bearer Authentication
# ---------------------------------------------------------------------------

# auto_error=False lets us return our own consistent 401 response.
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Resolve the authenticated user from a Bearer access token.

    Used by normal HTTP API routes.

    Raises:
        HTTPException(401): when credentials are missing, malformed,
        invalid, expired, or do not belong to a valid user.
    """

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )

    # -----------------------------------------------------------------------
    # Missing Authorization header
    # -----------------------------------------------------------------------

    if credentials is None:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Decode JWT
    # -----------------------------------------------------------------------

    try:
        payload = decode_access_token(
            credentials.credentials
        )
    except TokenError:
        # Never expose token/decode details.
        raise unauthorized

    # -----------------------------------------------------------------------
    # Extract subject
    # -----------------------------------------------------------------------

    subject = payload.get("sub")

    if subject is None:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Convert subject to UUID
    # -----------------------------------------------------------------------

    try:
        user_id = uuid.UUID(subject)
    except (ValueError, TypeError):
        raise unauthorized

    # -----------------------------------------------------------------------
    # Resolve user
    # -----------------------------------------------------------------------

    try:
        user = await auth_service.get_current_user(
            db,
            user_id,
        )
    except auth_service.AuthServiceError:
        raise unauthorized

    return user


# ---------------------------------------------------------------------------
# Active HTTP User
# ---------------------------------------------------------------------------

async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Ensure the authenticated HTTP user is active.
    """

    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive.",
        )

    return current_user


# ---------------------------------------------------------------------------
# WebSocket JWT Authentication
# ---------------------------------------------------------------------------

async def get_websocket_user(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Resolve the authenticated user for a WebSocket connection.

    Supported authentication methods:

    1. Authorization header:
       Authorization: Bearer <JWT>

    2. Query parameter:
       ?token=<JWT>

    The query parameter fallback is useful for browser WebSocket clients,
    because the native browser WebSocket API does not allow arbitrary
    Authorization headers to be set directly.

    Raises:
        WebSocketException(1008): when authentication fails.
    """

    unauthorized = WebSocketException(
        code=status.WS_1008_POLICY_VIOLATION,
        reason="Could not validate credentials.",
    )

    token: str | None = None

    # -----------------------------------------------------------------------
    # Method 1: Authorization header
    # -----------------------------------------------------------------------

    authorization = websocket.headers.get("authorization")

    if authorization:
        scheme, _, credentials = authorization.partition(" ")

        if scheme.lower() == "bearer" and credentials.strip():
            token = credentials.strip()

    # -----------------------------------------------------------------------
    # Method 2: Query parameter fallback
    # -----------------------------------------------------------------------

    if not token:
        query_token = websocket.query_params.get("token")

        if query_token:
            token = query_token.strip()

    # -----------------------------------------------------------------------
    # Token missing
    # -----------------------------------------------------------------------

    if not token:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Decode JWT
    # -----------------------------------------------------------------------

    try:
        payload = decode_access_token(token)
    except TokenError:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Extract subject
    # -----------------------------------------------------------------------

    subject = payload.get("sub")

    if subject is None:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Convert subject to UUID
    # -----------------------------------------------------------------------

    try:
        user_id = uuid.UUID(subject)
    except (ValueError, TypeError):
        raise unauthorized

    # -----------------------------------------------------------------------
    # Resolve user
    # -----------------------------------------------------------------------

    try:
        user = await auth_service.get_current_user(
            db,
            user_id,
        )
    except auth_service.AuthServiceError:
        raise unauthorized

    # -----------------------------------------------------------------------
    # Active account check
    # -----------------------------------------------------------------------

    if not user.is_active:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="This account is inactive.",
        )

    return user