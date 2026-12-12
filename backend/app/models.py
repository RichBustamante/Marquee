"""ORM models."""

from __future__ import annotations

import enum
from datetime import UTC, datetime

from sqlalchemy import Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    # Stored naive-UTC; serialized with an explicit UTC offset by the schemas.
    return datetime.now(UTC).replace(tzinfo=None)


class MediaType(enum.StrEnum):
    BOOK = "book"
    MOVIE = "movie"
    SHOW = "show"


class BookFormat(enum.StrEnum):
    EBOOK = "ebook"
    AUDIOBOOK = "audiobook"


class RequestStatus(enum.StrEnum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    FULFILLED = "fulfilled"
    REJECTED = "rejected"


def _enum(e: type[enum.Enum]) -> Enum:
    return Enum(e, native_enum=False, values_callable=lambda x: [m.value for m in x], length=20)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    is_admin: Mapped[bool] = mapped_column(default=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    """Incremented to invalidate all existing sessions (password change, deactivation)."""
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    requests: Mapped[list[MediaRequest]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class MediaRequest(Base):
    __tablename__ = "media_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    media_type: Mapped[MediaType] = mapped_column(_enum(MediaType), index=True)
    book_format: Mapped[BookFormat | None] = mapped_column(_enum(BookFormat))
    """Ebook or audiobook. Set for books only."""
    title: Mapped[str] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer)
    creator: Mapped[str | None] = mapped_column(String(300))
    """Author (books), director (movies) or network (shows), when known."""
    overview: Mapped[str | None] = mapped_column(Text)
    poster_url: Mapped[str | None] = mapped_column(String(1000))
    source: Mapped[str | None] = mapped_column(String(32))
    external_id: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(_enum(RequestStatus), default=RequestStatus.PENDING, index=True)
    admin_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="requests")
