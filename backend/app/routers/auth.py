from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..deps import get_current_user, get_db, get_settings_dep
from ..models import User
from ..schemas import ChangePasswordIn, LoginIn, LoginOut, UserOut
from ..security import COOKIE_NAME, create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def issue_session(response: Response, request: Request, user: User) -> str:
    settings: Settings = request.app.state.settings
    token = create_token(user.id, user.token_version, request.app.state.secret_key, settings.token_expire_minutes)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.token_expire_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    return token


@router.post("/login", response_model=LoginOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> LoginOut:
    limiter = request.app.state.login_limiter
    username = body.username.strip().lower()
    client_ip = request.client.host if request.client else "unknown"
    keys = (f"ip:{client_ip}", f"user:{username}")

    wait = limiter.retry_after(*keys)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {wait} seconds.",
            headers={"Retry-After": str(wait)},
        )

    user = db.scalar(select(User).where(User.username == username))
    if not verify_password(body.password, user.password_hash if user else None) or not (user and user.is_active):
        limiter.record_failure(*keys)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    limiter.reset(*keys)
    token = issue_session(response, request, user)
    return LoginOut(user=UserOut.model_validate(user), access_token=token)


@router.post("/logout", status_code=204)
def logout() -> Response:
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.post("/change-password", response_model=UserOut)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _settings: Settings = Depends(get_settings_dep),
) -> User:
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # sign out every other session
    db.add(user)
    db.commit()
    issue_session(response, request, user)
    return user
