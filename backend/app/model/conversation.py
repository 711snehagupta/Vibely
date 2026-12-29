"""
Vibely Backend - Conversation Model

SQLAlchemy ORM model for the `conversations` table. Contains database
structure, indexes, and ORM relationships only — no routes, schemas,
authentication, or business logic.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.model.conversation_member import ConversationMember
    from app.model.message import Message


class Conversation(Base):
    """
    Represents a chat conversation.

    A Conversation is a container for messages and can be either a
    direct one-to-one chat between two users or a group chat with
    multiple participants, distinguished by the `type` column. Actual
    membership is tracked through the related ConversationMember rows,
    not on this model directly.
    """

    __tablename__ = "conversations"
    __table_args__ = (
        Index("ix_conversations_created_at", "created_at"),
    )

    # -- Identity ---------------------------------------------------------
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    # -- Details ---------------------------------------------------------
    type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # -- Timestamps ---------------------------------------------------------
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # -- Relationships ---------------------------------------------------------
    members: Mapped[list["ConversationMember"]] = relationship(
        "ConversationMember",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )

    messages: Mapped[list["Message"]] = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Conversation id={self.id} type={self.type!r} name={self.name!r}>"