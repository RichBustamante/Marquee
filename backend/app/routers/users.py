from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import get_db, require_admin
from ..models import MediaRequest, User
from ..schemas import UserCreate, UserOut, UserUpdate, UserWithStats
from ..security import hash_password

router = APIRouter(prefix="/api/users", tags=["users"])


def _active_admin_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.is_admin, User.is_active)) or 0


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("", response_model=list[UserWithStats])
def list_users(db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> list[UserWithStats]:
    counts = dict(db.execute(select(MediaRequest.user_id, func.count()).group_by(MediaRequest.user_id)).all())
    users = db.scalars(select(User).order_by(User.username)).all()
    return [UserWithStats(**UserOut.model_validate(u).model_dump(), request_count=counts.get(u.id, 0)) for u in users]


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)) -> User:
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(status_code=409, detail="That username is already taken")
    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        is_admin=body.is_admin,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    user = _get_user_or_404(db, user_id)
    changes = body.model_dump(exclude_unset=True)

    losing_admin = (changes.get("is_admin") is False and user.is_admin) or (
        changes.get("is_active") is False and user.is_active and user.is_admin
    )
    if user.id == admin.id and losing_admin:
        raise HTTPException(status_code=400, detail="You can't remove your own admin access or deactivate yourself")
    if losing_admin and _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail="At least one active admin is required")

    if "is_admin" in changes and changes["is_admin"] is not None:
        user.is_admin = changes["is_admin"]
    if "is_active" in changes and changes["is_active"] is not None:
        if user.is_active and not changes["is_active"]:
            user.token_version += 1
        user.is_active = changes["is_active"]
    if changes.get("password"):
        user.password_hash = hash_password(changes["password"])
        user.token_version += 1

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)) -> Response:
    user = _get_user_or_404(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You can't delete your own account")
    if user.is_admin and user.is_active and _active_admin_count(db) <= 1:
        raise HTTPException(status_code=400, detail="At least one active admin is required")
    db.delete(user)
    db.commit()
    return Response(status_code=204)
