"""
Vibely Backend - Auth Service

Authentication business logic: user lookup, registration, credential
verification, token issuance, and password-reset flow. No routes, no
schemas, no password-hashing/JWT implementation — those are reused from
app.utils.security. Database errors are rolled back here; HTTP translation
is the caller's (routes/dependencies) responsibility.
"""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.model.user import User
from app.schema.auth import RegisterRequest
from app.utils.security import (
    InvalidTokenError,
    TokenError,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Service-level exceptions
# ---------------------------------------------------------------------------
# Generic, HTTP-agnostic errors. Routes/dependencies translate these into
# the appropriate status codes.
class AuthServiceError(Exception):
    """Base exception for auth service failures."""


class EmailAlreadyExistsError(AuthServiceError):
    """Raised when registering with an email that is already in use."""


class UsernameAlreadyExistsError(AuthServiceError):
    """Raised when registering with a username that is already in use."""


class InvalidCredentialsError(AuthServiceError):
    """Raised when login email/password do not match."""


class InactiveUserError(AuthServiceError):
    """Raised when an action is attempted for a deactivated user."""


class UserNotFoundError(AuthServiceError):
    """Raised when a referenced user does not exist."""


# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------
async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    """Returns the User with the given email, or None if not found."""
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Returns the User with the given id, or None if not found."""
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
async def register_user(db: AsyncSession, data: RegisterRequest) -> User:
    """
    Creates a new user account.

    Raises:
        EmailAlreadyExistsError: if the email is already registered.
        UsernameAlreadyExistsError: if the username is already taken.
    """
    if await get_user_by_email(db, data.email):
        raise EmailAlreadyExistsError("A user with this email already exists.")

    result = await db.execute(select(User).where(User.username == data.username))
    if result.scalar_one_or_none():
        raise UsernameAlreadyExistsError("This username is already taken.")

    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
    )

    try:
        db.add(user)
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        logger.error("Database error while registering user.")
        raise

    await db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    """
    Verifies login credentials.

    Returns None if the email/password combination is invalid. If the
    credentials are valid for a temporarily deactivated account, the
    account is reactivated and committed before returning the user.

    Password verification always happens before reactivation, so an
    incorrect password can never reactivate an account.
    """
    user = await get_user_by_email(db, email)
    if user is None:
        return None

    if not verify_password(password, user.password_hash):
        return None

    if not user.is_active:
        user.is_active = True
        try:
            await db.commit()
        except SQLAlchemyError:
            await db.rollback()
            logger.exception(
                "Database error while reactivating user_id=%s during login.",
                user.id,
            )
            raise

        await db.refresh(user)
        logger.info("Deactivated account reactivated after successful login: user_id=%s", user.id)

    return user


def create_login_token(user: User) -> str:
    """Issues a signed access token for an authenticated user."""
    return create_access_token(subject=str(user.id))


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------
async def request_password_reset(db: AsyncSession, email: str) -> dict[str, Any] | None:
    """
    Begins a password-reset flow for the given email.

    Returns a dict with the raw reset token (to be emailed by a future
    email service — never logged or persisted as-is) and its hash (safe
    to persist for single-use/lookup purposes), or None if no account
    matches the email. Callers should treat a None result the same as a
    successful call at the API layer, to avoid leaking account existence.
    """
    user = await get_user_by_email(db, email)
    if user is None:
        return None

    reset_token = create_password_reset_token(subject=str(user.id))
    logger.info("Password reset requested for user_id=%s", user.id)

    return {
        "user_id": user.id,
        "reset_token": reset_token,
        "reset_token_hash": hash_reset_token(reset_token),
    }


async def reset_password(db: AsyncSession, token: str, new_password: str) -> User:
    """
    Completes a password reset using a previously issued reset token.

    Raises:
        TokenExpiredError: if the token has expired.
        InvalidTokenError: if the token is malformed or not a reset token.
        UserNotFoundError: if the token's subject no longer maps to a user.
    """
    try:
        payload = decode_password_reset_token(token)
    except TokenError:
        logger.warning("Password reset failed: invalid or expired token.")
        raise

    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise InvalidTokenError("Invalid user identifier in token.") from exc

    user = await get_user_by_id(db, user_id)
    if user is None:
        raise UserNotFoundError("No user found for this reset token.")

    user.password_hash = hash_password(new_password)

    try:
        await db.commit()
    except SQLAlchemyError:
        await db.rollback()
        logger.error("Database error while resetting password for user_id=%s", user_id)
        raise

    await db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Current user resolution
# ---------------------------------------------------------------------------
async def get_current_user(db: AsyncSession, user_id: uuid.UUID) -> User:
    """
    Resolves the currently authenticated user from a token subject.

    Raises:
        UserNotFoundError: if no user matches the given id.
        InactiveUserError: if the user account has been deactivated.
    """
    user = await get_user_by_id(db, user_id)
    if user is None:
        raise UserNotFoundError("User not found.")

    if not user.is_active:
        raise InactiveUserError("This user account is inactive.")

    return user
