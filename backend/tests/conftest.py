from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

ADMIN_USER = "admin"
ADMIN_PASS = "admin-password-123"

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict | list:
    return json.loads((FIXTURES / name).read_text())


JELLYSEERR_URL = "http://jellyseerr.test:5055"
JELLYSEERR_KEY = "jelly-key"
CHAPTARR_URL = "http://chaptarr.test:8789"
CHAPTARR_KEY = "chap-key"


def fake_upstream(request: httpx.Request) -> httpx.Response:
    """Mock of Jellyseerr and Chaptarr as used by the search endpoint."""
    host = request.url.host
    key = request.headers.get("x-api-key")
    if host == "jellyseerr.test" and request.url.path == "/api/v1/search":
        if key != JELLYSEERR_KEY:
            return httpx.Response(403)
        page = request.url.params.get("page", "1")
        return httpx.Response(200, json=load_fixture(f"jellyseerr_search_p{page}.json"))
    if host == "chaptarr.test" and request.url.path == "/api/v1/book/lookup":
        if key != CHAPTARR_KEY:
            return httpx.Response(401)
        # Mirror the Chaptarr bug where ebook-scoped remote lookups return nothing.
        if request.url.params.get("mediaType") == "ebook":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=load_fixture("chaptarr_lookup.json"))
    return httpx.Response(404)


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the minimum bcrypt cost in tests so the suite stays fast."""
    import bcrypt

    real_gensalt = bcrypt.gensalt
    monkeypatch.setattr(bcrypt, "gensalt", lambda rounds=4, prefix=b"2b": real_gensalt(4, prefix))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        secret_key="test-secret-key-that-is-long-enough-for-hs256",
        admin_username=ADMIN_USER,
        admin_password=ADMIN_PASS,
        login_max_attempts=3,
        login_window_seconds=60,
        static_dir="",
        jellyseerr_url=JELLYSEERR_URL,
        jellyseerr_api_key=JELLYSEERR_KEY,
        chaptarr_url=CHAPTARR_URL,
        chaptarr_api_key=CHAPTARR_KEY,
    )


@pytest.fixture
def make_client(settings: Settings) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def _make(transport: httpx.AsyncBaseTransport | None = None, **overrides) -> TestClient:
        s = settings.model_copy(update=overrides) if overrides else settings
        app = create_app(s, metadata_transport=transport or httpx.MockTransport(fake_upstream))
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def login(client: TestClient, username: str, password: str) -> TestClient:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    return login(client, ADMIN_USER, ADMIN_PASS)


@pytest.fixture
def new_user(admin: TestClient, client: TestClient) -> Callable[..., TestClient]:
    """Create a user via the admin API and return a separate client logged in as them."""

    def _new(username: str = "alice", password: str = "alice-password", is_admin: bool = False):
        r = admin.post("/api/users", json={"username": username, "password": password, "is_admin": is_admin})
        assert r.status_code == 201, r.text
        other = TestClient(client.app)
        return login(other, username, password)

    return _new
