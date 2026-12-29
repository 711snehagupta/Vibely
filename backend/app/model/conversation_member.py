
"""
Vibely Backend - ConversationMember Model

SQLAlchemy ORM model for the conversation_members table.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.model.conversation import Conversation
    from app.model.user import User


class ConversationMember(Base):
    """Represents a user's membership in a conversation."""

    __tablename__ = "conversation_members"

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "user_id",
            name="uq_conversation_members_conversation_user",
        ),
        Index(
            "ix_conversation_members_joined_at",
            "joined_at",
        ),
        Index(
            "ix_conversation_members_last_read_at",
            "last_read_at",
        ),
    )

    # Identity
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

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Timestamps
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Latest time this user read this conversation
    last_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )

    # Relationships
    conversation: Mapped["Conversation"] = relationship(
        "Conversation",
        back_populates="members",
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="conversation_memberships",
    )

    def __repr__(self) -> str:
        return (
            f"<ConversationMember id={self.id} "
            f"conversation_id={self.conversation_id} "
            f"user_id={self.user_id}>"
        )
