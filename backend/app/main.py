"""Application factory."""

from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from . import __version__
from .config import Settings, get_settings
from .db import Base, make_engine, make_session_factory, upgrade_schema
from .metadata import MetadataService
from .models import User
from .routers import auth, requests, search, users
from .security import LoginRateLimiter, hash_password, resolve_secret_key

log = logging.getLogger("marquee")


def bootstrap_admin(session_factory, settings: Settings) -> None:
    """Create the first admin account if the database has no users."""
    with session_factory() as db:
        if db.scalar(select(func.count()).select_from(User)):
            return
        username = settings.admin_username.strip().lower() or "admin"
        password = settings.admin_password
        generated = not password
        if generated:
            password = secrets.token_urlsafe(12)
        db.add(User(username=username, password_hash=hash_password(password), is_admin=True))
        db.commit()
        if generated:
            banner = "=" * 64
            log.warning(
                "\n%s\n  Created admin account\n    username: %s\n    password: %s\n"
                "  Sign in and change this password from the Account page.\n%s",
                banner,
                username,
                password,
                banner,
            )
        else:
            log.info("Created admin account %r from MRM_ADMIN_PASSWORD", username)


def create_app(
    settings: Settings | None = None,
    metadata_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    upgrade_schema(engine)
    session_factory = make_session_factory(engine)
    bootstrap_admin(session_factory, settings)

    metadata = MetadataService(
        jellyseerr_url=settings.jellyseerr_url,
        jellyseerr_api_key=settings.jellyseerr_api_key,
        chaptarr_url=settings.chaptarr_url,
        chaptarr_api_key=settings.chaptarr_api_key,
        timeout=settings.metadata_timeout,
        transport=metadata_transport,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        await metadata.aclose()
        engine.dispose()

    app = FastAPI(title="Marquee", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.secret_key = resolve_secret_key(settings.secret_key, settings.secret_key_file)
    app.state.metadata = metadata
    app.state.login_limiter = LoginRateLimiter(settings.login_max_attempts, settings.login_window_seconds)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    for router in (auth.router, users.router, requests.router, search.router):
        app.include_router(router)

    @app.get("/api/health", tags=["meta"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    _mount_frontend(app, settings.static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: str) -> None:
    if not static_dir:
        return
    root = Path(static_dir).resolve()
    index = root / "index.html"
    if not index.is_file():
        log.warning("MRM_STATIC_DIR=%s has no index.html; frontend not served", static_dir)
        return

    if (root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="Not found")
        if full_path:
            candidate = (root / full_path).resolve()
            if candidate.is_file() and root in candidate.parents:
                return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def app_factory() -> FastAPI:  # used by `uvicorn app.main:app_factory --factory`
    return create_app()
