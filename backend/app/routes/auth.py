"""
Vibely Backend - Auth Routes

HTTP layer for authentication: register, login, forgot/reset password,
and the current-user endpoint. Routes only translate between HTTP and
`auth_service` — no business logic lives here.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.connection import get_db
from app.dependencies import get_current_user
from app.model.user import User
from app.schema.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth_service
from app.utils.security import TokenError

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Generic message for both forgot-password branches so account existence
# is never revealed through response differences.
_FORGOT_PASSWORD_MESSAGE = "If an account with that email exists, a reset link has been sent."


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterRequest, db: AsyncSession = Depends(get_db)) -> User:
    """Creates a new user account."""
    try:
        return await auth_service.register_user(db, data)
    except auth_service.EmailAlreadyExistsError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    except auth_service.UsernameAlreadyExistsError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken.")


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Authenticates a user and issues an access token."""
    user = await auth_service.authenticate_user(db, data.email, data.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = auth_service.create_login_token(user)
    return TokenResponse(access_token=access_token)


@router.post("/forgot-password", status_code=status.HTTP_200_OK)
async def forgot_password(data: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """
    Starts a password-reset flow. Always returns the same generic message
    regardless of whether the email is registered, to avoid leaking
    account existence. The raw reset token is never returned, logged, or
    otherwise exposed here — a future email service is responsible for
    delivering it out of band.
    """
    await auth_service.request_password_reset(db, data.email)
    return {"message": _FORGOT_PASSWORD_MESSAGE}


@router.post("/reset-password", status_code=status.HTTP_200_OK)
async def reset_password(data: ResetPasswordRequest, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Completes a password reset using a valid reset token."""
    try:
        await auth_service.reset_password(db, data.token, data.new_password)
    except TokenError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")
    except auth_service.UserNotFoundError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    return {"message": "Password has been reset successfully."}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Returns the currently authenticated user."""
    return current_user