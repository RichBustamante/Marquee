"""Request/response schemas."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from .models import BookFormat, MediaType, RequestStatus


def _as_utc(v: datetime) -> datetime:
    return v if v.tzinfo else v.replace(tzinfo=UTC)


UTCDatetime = Annotated[datetime, AfterValidator(_as_utc)]

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,31}$")


def _clean_username(v: str) -> str:
    v = v.strip().lower()
    if not USERNAME_RE.match(v):
        raise ValueError(
            "Username must be 2–32 characters: letters, digits, '.', '_' or '-', starting with a letter or digit"
        )
    return v


def _check_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    if len(v.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return v


def _check_http_url(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    if not v:
        return None
    if not re.match(r"^https?://", v, re.IGNORECASE):
        raise ValueError("Image URL must start with http:// or https://")
    return v


def _blank_to_none(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


Username = Annotated[str, AfterValidator(_clean_username)]
Password = Annotated[str, AfterValidator(_check_password)]
HttpUrl = Annotated[str | None, AfterValidator(_check_http_url)]
OptText = Annotated[str | None, AfterValidator(_blank_to_none)]


# ---------------------------------------------------------------- auth / users


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_admin: bool
    is_active: bool
    created_at: UTCDatetime


class UserWithStats(UserOut):
    request_count: int = 0


class LoginOut(BaseModel):
    user: UserOut
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: Password


class UserCreate(BaseModel):
    username: Username
    password: Password
    is_admin: bool = False


class UserUpdate(BaseModel):
    is_admin: bool | None = None
    is_active: bool | None = None
    password: Password | None = None


# ---------------------------------------------------------------- media requests


class RequestCreate(BaseModel):
    media_type: MediaType
    book_format: BookFormat | None = None
    """Required for books (ebook or audiobook); must be empty for movies and shows."""
    title: str = Field(min_length=1, max_length=300)
    year: int | None = Field(default=None, ge=1000, le=2100)
    creator: OptText = Field(default=None, max_length=300)
    overview: OptText = Field(default=None, max_length=5000)
    poster_url: HttpUrl = Field(default=None, max_length=1000)
    source: OptText = Field(default=None, max_length=32)
    external_id: OptText = Field(default=None, max_length=100)
    notes: OptText = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title is required")
        return v

    @model_validator(mode="after")
    def _check_format(self) -> RequestCreate:
        if self.media_type is MediaType.BOOK and self.book_format is None:
            raise ValueError("Choose ebook or audiobook for a book request")
        if self.media_type is not MediaType.BOOK and self.book_format is not None:
            raise ValueError("Only book requests have an ebook/audiobook format")
        return self


class RequestUpdate(BaseModel):
    # Owner (while pending) may edit notes. Admins may edit everything.
    notes: OptText = Field(default=None, max_length=2000)
    status: RequestStatus | None = None
    book_format: BookFormat | None = None
    admin_note: OptText = Field(default=None, max_length=2000)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    year: int | None = Field(default=None, ge=1000, le=2100)
    creator: OptText = Field(default=None, max_length=300)
    poster_url: HttpUrl = Field(default=None, max_length=1000)


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    media_type: MediaType
    book_format: BookFormat | None
    title: str
    year: int | None
    creator: str | None
    overview: str | None
    poster_url: str | None
    source: str | None
    external_id: str | None
    notes: str | None
    status: RequestStatus
    admin_note: str | None
    created_at: UTCDatetime
    updated_at: UTCDatetime
    user_id: int
    requested_by: str


class RequestPage(BaseModel):
    items: list[RequestOut]
    total: int
    page: int
    page_size: int


class RequestStats(BaseModel):
    total: int
    by_status: dict[RequestStatus, int]
    by_type: dict[MediaType, int]


# ---------------------------------------------------------------- metadata search


class MetadataResult(BaseModel):
    media_type: MediaType
    book_format: BookFormat | None = None
    source: str
    external_id: str
    title: str
    year: int | None = None
    creator: str | None = None
    overview: str | None = None
    poster_url: str | None = None
