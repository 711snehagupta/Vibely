"""
Vibely Backend - Security Utilities

Password hashing/verification, JWT access-token creation/decoding, and
password-reset token generation/verification. No database access, no
routes, no schemas, no business logic — pure, reusable security helpers.
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Final

import bcrypt
import jwt

from app.config import settings

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------
# Kept generic on purpose: callers (services/routes) decide how to translate
# these into HTTP responses. Messages never include the token, secret, or
# any raw claim values.
class TokenError(Exception):
    """Base exception for token validation failures."""


class TokenExpiredError(TokenError):
    """Raised when a token has expired."""


class InvalidTokenError(TokenError):
    """Raised when a token is malformed, tampered with, or has the wrong type."""


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ACCESS_TOKEN_TYPE: Final[str] = "access"
PASSWORD_RESET_TOKEN_TYPE: Final[str] = "password_reset"
PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: Final[int] = 15

_BCRYPT_ROUNDS: Final[int] = 12


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    """Hashes a plaintext password with bcrypt. Never log the input."""
    salt = bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plaintext password against a bcrypt hash. Never raises on mismatch."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        # Malformed hash (e.g. corrupted data) — treat as a failed verification.
        return False


# ---------------------------------------------------------------------------
# JWT access tokens
# ---------------------------------------------------------------------------
def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """
    Creates a signed JWT access token for the given subject (typically a
    user id). Includes `sub`, `exp`, `iat`, and a `type` claim so this
    token cannot be confused with a password-reset token.
    """
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    payload: dict[str, Any] = {
        "sub": subject,
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """
    Decodes and validates an access token.

    Raises:
        TokenExpiredError: if the token has expired.
        InvalidTokenError: if the token is malformed, has an invalid
            signature, or is not an access token.
    """
    payload = _decode_token(token)

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidTokenError("Token is not a valid access token.")

    return payload


# ---------------------------------------------------------------------------
# Password reset tokens
# ---------------------------------------------------------------------------
def create_password_reset_token(subject: str) -> str:
    """
    Creates a short-lived, single-purpose password-reset JWT for the given
    subject (typically a user id). Distinct `type` claim and a short
    expiry prevent this token from being usable as an access token, and a
    `jti` claim lets callers track/invalidate individual reset requests.
    """
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)

    payload: dict[str, Any] = {
        "sub": subject,
        "type": PASSWORD_RESET_TOKEN_TYPE,
        "iat": now,
        "exp": expire,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_password_reset_token(token: str) -> dict[str, Any]:
    """
    Decodes and validates a password-reset token.

    Raises:
        TokenExpiredError: if the token has expired.
        InvalidTokenError: if the token is malformed, has an invalid
            signature, or is not a password-reset token.
    """
    payload = _decode_token(token)

    if payload.get("type") != PASSWORD_RESET_TOKEN_TYPE:
        raise InvalidTokenError("Token is not a valid password reset token.")

    return payload


def hash_reset_token(token: str) -> str:
    """
    Produces a deterministic, non-reversible digest of a reset token for
    at-rest storage (e.g. to mark a token as used, or to look it up
    without ever persisting the raw token). SHA-256 is appropriate here
    because the token itself is already high-entropy and short-lived,
    unlike a user-chosen password.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_reset_token_hash(token: str, token_hash: str) -> bool:
    """Constant-time comparison of a raw token against its stored hash."""
    return secrets.compare_digest(hash_reset_token(token), token_hash)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------
def _decode_token(token: str) -> dict[str, Any]:
    """
    Shared JWT decoding logic. Never includes the token, secret, or raw
    PyJWT exception text in what it raises — only a generic error type.
    """
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("Token is invalid.") from exc