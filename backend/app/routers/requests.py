from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..deps import get_current_user, get_db
from ..models import MediaRequest, MediaType, RequestStatus, User, utcnow
from ..schemas import RequestCreate, RequestOut, RequestPage, RequestStats, RequestUpdate

router = APIRouter(prefix="/api/requests", tags=["requests"])

SortKey = Literal["newest", "oldest", "updated", "title", "year"]
STATUS_LABELS = {
    RequestStatus.PENDING: "Pending",
    RequestStatus.IN_PROGRESS: "In progress",
    RequestStatus.FULFILLED: "Fulfilled",
    RequestStatus.REJECTED: "Declined",
}


def _format_suffix(req: MediaRequest) -> str:
    return f" ({req.book_format.value})" if req.book_format else ""


def to_out(req: MediaRequest) -> RequestOut:
    return RequestOut.model_validate(
        {
            **{c: getattr(req, c) for c in RequestOut.model_fields if c != "requested_by"},
            "requested_by": req.user.username,
        }
    )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _scoped(stmt: Select, user: User, user_id: int | None) -> Select:
    """Non-admins only ever see their own requests; admins may filter by user."""
    if not user.is_admin:
        return stmt.where(MediaRequest.user_id == user.id)
    if user_id is not None:
        return stmt.where(MediaRequest.user_id == user_id)
    return stmt


def _get_visible(db: Session, request_id: int, user: User) -> MediaRequest:
    req = db.get(MediaRequest, request_id, options=[joinedload(MediaRequest.user)])
    if req is None or (not user.is_admin and req.user_id != user.id):
        raise HTTPException(status_code=404, detail="Request not found")
    return req


@router.get("", response_model=RequestPage)
def list_requests(
    media_type: list[MediaType] | None = Query(None),
    status: list[RequestStatus] | None = Query(None),
    q: str | None = Query(None, max_length=200, description="Search title, creator and notes"),
    user_id: int | None = Query(None, description="Admin only: filter by requester"),
    sort: SortKey = "newest",
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RequestPage:
    stmt = _scoped(select(MediaRequest), user, user_id)
    if media_type:
        stmt = stmt.where(MediaRequest.media_type.in_(media_type))
    if status:
        stmt = stmt.where(MediaRequest.status.in_(status))
    if q and q.strip():
        pattern = f"%{_escape_like(q.strip())}%"
        stmt = stmt.where(
            or_(
                MediaRequest.title.ilike(pattern, escape="\\"),
                MediaRequest.creator.ilike(pattern, escape="\\"),
                MediaRequest.notes.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    order = {
        "newest": [MediaRequest.created_at.desc(), MediaRequest.id.desc()],
        "oldest": [MediaRequest.created_at.asc(), MediaRequest.id.asc()],
        "updated": [MediaRequest.updated_at.desc(), MediaRequest.id.desc()],
        "title": [func.lower(MediaRequest.title).asc(), MediaRequest.id.asc()],
        "year": [MediaRequest.year.desc().nulls_last(), MediaRequest.id.desc()],
    }[sort]
    rows = db.scalars(
        stmt.options(joinedload(MediaRequest.user)).order_by(*order).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return RequestPage(items=[to_out(r) for r in rows], total=total, page=page, page_size=page_size)


@router.get("/stats", response_model=RequestStats)
def request_stats(
    user_id: int | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RequestStats:
    base = _scoped(select(MediaRequest), user, user_id).subquery()
    by_status = dict(db.execute(select(base.c.status, func.count()).group_by(base.c.status)).all())
    by_type = dict(db.execute(select(base.c.media_type, func.count()).group_by(base.c.media_type)).all())
    return RequestStats(
        total=sum(by_status.values()),
        by_status={s: by_status.get(s.value, by_status.get(s, 0)) for s in RequestStatus},
        by_type={t: by_type.get(t.value, by_type.get(t, 0)) for t in MediaType},
    )


@router.post("", response_model=RequestOut, status_code=201)
def create_request(
    body: RequestCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RequestOut:
    # Reject duplicates of anything still open or already fulfilled.
    # Same title (case-insensitive) counts as a duplicate unless both sides have
    # different known years (e.g. a 1978 vs. 2004 remake). Same provider ID always does.
    title_match = func.lower(MediaRequest.title) == body.title.lower()
    if body.year:
        title_match = title_match & or_(MediaRequest.year == body.year, MediaRequest.year.is_(None))
    match = [title_match]
    if body.external_id and body.source:
        match.append((MediaRequest.source == body.source) & (MediaRequest.external_id == body.external_id))

    where = [
        MediaRequest.media_type == body.media_type,
        MediaRequest.status != RequestStatus.REJECTED,
        or_(*match),
    ]
    if body.book_format is not None:
        # The ebook and the audiobook of one title are separate requests.
        # Book requests made before formats existed match either.
        where.append(or_(MediaRequest.book_format == body.book_format, MediaRequest.book_format.is_(None)))

    existing = db.scalar(select(MediaRequest).options(joinedload(MediaRequest.user)).where(*where).limit(1))
    if existing is not None:
        who = "you" if existing.user_id == user.id else "someone else"
        raise HTTPException(
            status_code=409,
            detail={
                "message": f"“{existing.title}”{_format_suffix(existing)} was already requested by {who} "
                f"(status: {STATUS_LABELS[existing.status]}).",
                "existing_id": existing.id if (user.is_admin or existing.user_id == user.id) else None,
                "status": existing.status.value,
            },
        )

    req = MediaRequest(user_id=user.id, **body.model_dump())
    db.add(req)
    db.commit()
    db.refresh(req)
    req.user = user
    return to_out(req)


@router.get("/{request_id}", response_model=RequestOut)
def get_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> RequestOut:
    return to_out(_get_visible(db, request_id, user))


ADMIN_ONLY_FIELDS = {"status", "admin_note", "title", "year", "creator", "poster_url", "book_format"}


@router.patch("/{request_id}", response_model=RequestOut)
def update_request(
    request_id: int,
    body: RequestUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> RequestOut:
    req = _get_visible(db, request_id, user)
    changes = body.model_dump(exclude_unset=True)

    if not user.is_admin:
        forbidden = ADMIN_ONLY_FIELDS & changes.keys()
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail=f"Only an admin can change: {', '.join(sorted(forbidden))}",
            )
        if req.status is not RequestStatus.PENDING:
            raise HTTPException(status_code=400, detail="Requests can only be edited while they are pending")

    if "status" in changes and changes["status"] is None:
        raise HTTPException(status_code=422, detail="status cannot be null")
    if "title" in changes and not (changes["title"] or "").strip():
        raise HTTPException(status_code=422, detail="title cannot be empty")
    if "book_format" in changes:
        if req.media_type is not MediaType.BOOK:
            raise HTTPException(status_code=422, detail="Only book requests have an ebook/audiobook format")
        if changes["book_format"] is None:
            raise HTTPException(status_code=422, detail="book_format cannot be null")

    for field, value in changes.items():
        setattr(req, field, value.strip() if field == "title" else value)
    req.updated_at = utcnow()
    db.commit()
    db.refresh(req)
    return to_out(req)


@router.delete("/{request_id}", status_code=204)
def delete_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    req = _get_visible(db, request_id, user)
    if not user.is_admin and req.status is not RequestStatus.PENDING:
        raise HTTPException(status_code=400, detail="Only pending requests can be cancelled")
    db.delete(req)
    db.commit()
    return Response(status_code=204)
