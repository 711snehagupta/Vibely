"""
Vibely Backend - Message Model

SQLAlchemy ORM model for the `messages` table: individual chat messages
sent inside a Conversation. Contains database structure, constraints,
indexes, and ORM relationships only — no routes, schemas, authentication,
WebSocket handlers, or business logic.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.model.conversation import Conversation
    from app.model.user import User


class Message(Base):
    """Represents a single message sent inside a conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "(content IS NOT NULL AND length(trim(content)) > 0) "
            "OR (media_url IS NOT NULL AND length(trim(media_url)) > 0)",
            name="ck_messages_content_or_media_present",
        ),
    )

    # -- Identity ---------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # -- Content ---------------------------------------------------------
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    message_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    media_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # -- Timestamps ---------------------------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # -- Relationships ---------------------------------------------------------
    conversation: Mapped["Conversation"] = relationship(
        "Conversation",
        back_populates="messages",
    )

    sender: Mapped["User"] = relationship(
        "User",
        back_populates="messages",
    )

    def __repr__(self) -> str:
        return (
            f"<Message id={self.id} conversation_id={self.conversation_id} "
            f"sender_id={self.sender_id} message_type={self.message_type!r}>"
        )