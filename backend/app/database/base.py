"""
Vibely Backend - Declarative Base

Defines the single SQLAlchemy declarative base class that every ORM model
(User, Post, Comment, Like, Follow, Message, etc.) will inherit from.

This module contains no engine, no session, no tables, and no models —
it exists purely so model files and Alembic migrations share one
consistent metadata registry.

Usage:
    from app.database.base import Base

    class User(Base):
        __tablename__ = "users"
        ...
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base for all Vibely SQLAlchemy models."""

    pass