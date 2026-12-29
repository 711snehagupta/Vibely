
"""
Vibely Backend - Notification Model

SQLAlchemy ORM model for the `notifications` table. Contains database
structure, constraints, indexes, and ORM relationships only — no routes,
schemas, authentication, or business logic.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.model.post import Post
    from app.model.user import User


class Notification(Base):
    """Represents a single notification delivered to a user."""

    __tablename__ = "notifications"

    # -- Identity ---------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # -- Recipient / actor / related post ---------------------------------
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    post_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # -- Content ----------------------------------------------------------
    type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # -- Status -----------------------------------------------------------
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
        index=True,
    )

    # -- Timestamps -------------------------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    # -- Relationships ----------------------------------------------------
    user: Mapped["User"] = relationship(
        "User",
        foreign_keys="Notification.user_id",
        back_populates="notifications",
    )

    actor: Mapped["User | None"] = relationship(
        "User",
        foreign_keys="Notification.actor_user_id",
        back_populates="sent_notifications",
    )

    post: Mapped["Post | None"] = relationship(
        "Post",
        back_populates="notifications",
    )

    def __repr__(self) -> str:
        return (
            f"<Notification id={self.id} "
            f"user_id={self.user_id} "
            f"type={self.type!r} "
            f"is_read={self.is_read}>"
        )
