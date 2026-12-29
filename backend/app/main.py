from __future__ import annotations

"""
Vibely Backend - Application Entrypoint

Wires together configuration, logging, lifespan, middleware,
exception handlers, and routers.

Business logic belongs in services.
Database logic belongs in database/model modules.
Authentication logic belongs in dependencies/auth modules.

Run with:
    uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

from app.routes.auth import router as auth_router
from app.routes.comment import router as comment_router
from app.routes.conversation import router as conversation_router
from app.routes.conversation_member import (
    router as conversation_member_router,
)
from app.routes.follow import router as follow_router
from app.routes.like import router as like_router
from app.routes.message import router as message_router
from app.routes.media import router as media_router
from app.routes.notification import router as notification_router
from app.routes.post import router as post_router
from app.routes.saved_post import router as saved_post_router
from app.routes.user import router as user_router
from app.routes.websocket import router as websocket_router


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=settings.LOG_LEVEL,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)

logger = logging.getLogger("vibely")


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Application startup/shutdown lifecycle.

    Keep this thin. Database pools, cache clients, background workers,
    and external service clients should be initialized in their own
    modules and called from here when required.
    """

    logger.info(
        "Starting Vibely API (env=%s)",
        settings.ENVIRONMENT,
    )

    # Add startup initialization here later if required.

    yield

    logger.info("Shutting down Vibely API")

    # Add shutdown cleanup here later if required.


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------

API_V1_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    """
    Application factory.

    Creates and configures the FastAPI application.
    """

    app = FastAPI(
        title="Vibely API",
        description="Backend API powering the Vibely social media platform.",
        version="1.0.0",
        docs_url="/docs" if settings.ENABLE_DOCS else None,
        redoc_url="/redoc" if settings.ENABLE_DOCS else None,
        openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
        lifespan=lifespan,
    )

    configure_cors(app)
    configure_exception_handlers(app)
    configure_routers(app)

    return app


# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------

def configure_cors(app: FastAPI) -> None:
    """
    Configure CORS from environment-driven settings.
    """

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


# ---------------------------------------------------------------------------
# Exception Handlers
# ---------------------------------------------------------------------------

def configure_exception_handlers(app: FastAPI) -> None:
    """
    Centralized exception handling.

    Keeps API error responses consistent and prevents internal
    implementation details from being returned to clients.
    """

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        logger.warning(
            "HTTP %s at %s: %s",
            exc.status_code,
            request.url.path,
            exc.detail,
        )

        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": exc.detail,
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        logger.info(
            "Validation error at %s",
            request.url.path,
        )

        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "success": False,
                "error": "Validation failed",
                "details": exc.errors(),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.error(
            "Unhandled error at %s: %s",
            request.url.path,
            type(exc).__name__,
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "error": "Internal server error",
            },
        )


# ---------------------------------------------------------------------------
# Router Registration
# ---------------------------------------------------------------------------

def configure_routers(app: FastAPI) -> None:
    """
    Register all currently implemented API routers.

    Feature-specific prefixes are already defined inside the route modules,
    so main.py adds only the API version prefix.
    """

    # -----------------------------------------------------------------------
    # Authentication
    # -----------------------------------------------------------------------

    app.include_router(
        auth_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Users
    # -----------------------------------------------------------------------

    app.include_router(
        user_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Posts
    # -----------------------------------------------------------------------

    app.include_router(
        post_router,
        prefix=API_V1_PREFIX,
    )
     # -----------------------------------------------------------------------
# Media
# -----------------------------------------------------------------------
    app.include_router(
        media_router,
        prefix=API_V1_PREFIX,
)

    # -----------------------------------------------------------------------
    # Comments
    # -----------------------------------------------------------------------

    app.include_router(
        comment_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Likes
    # -----------------------------------------------------------------------

    app.include_router(
        like_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Follows
    # -----------------------------------------------------------------------

    app.include_router(
        follow_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Saved Posts
    # -----------------------------------------------------------------------

    app.include_router(
        saved_post_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Notifications
    # -----------------------------------------------------------------------

    app.include_router(
        notification_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Conversations
    # -----------------------------------------------------------------------

    app.include_router(
        conversation_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Conversation Members
    # -----------------------------------------------------------------------

    app.include_router(
        conversation_member_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # Messages
    # -----------------------------------------------------------------------

    app.include_router(
        message_router,
        prefix=API_V1_PREFIX,
    )

    # -----------------------------------------------------------------------
    # WebSocket
    # -----------------------------------------------------------------------

    app.include_router(
        websocket_router,
        prefix=API_V1_PREFIX,
    )

    register_root_endpoints(app)


# ---------------------------------------------------------------------------
# Root / Health Endpoints
# ---------------------------------------------------------------------------

def register_root_endpoints(app: FastAPI) -> None:
    """
    Register root and health-check endpoints.
    """

    # -----------------------------------------------------------------------
    # Root Endpoint
    # -----------------------------------------------------------------------

    @app.get(
        "/",
        tags=["Root"],
    )
    async def root() -> dict:
        """
        Confirm that the Vibely API is running.
        """

        return {
            "success": True,
            "message": "Vibely API is running",
            "version": "1.0.0",
            "docs": "/docs" if settings.ENABLE_DOCS else None,
        }

    # -----------------------------------------------------------------------
    # Health Endpoint
    # -----------------------------------------------------------------------

    @app.get(
        "/health",
        tags=["Root"],
    )
    async def health() -> dict:
        """
        Lightweight health check for load balancers and monitoring.
        """

        return {
            "status": "healthy",
        }


# ---------------------------------------------------------------------------
# Application Instance
# ---------------------------------------------------------------------------

app = create_app()