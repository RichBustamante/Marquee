from __future__ import annotations

from fastapi.testclient import TestClient

from app.security import COOKIE_NAME

from .conftest import ADMIN_PASS, ADMIN_USER, login


def test_health(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.headers["x-frame-options"] == "DENY"


def test_bootstrap_admin_and_login_sets_cookie(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"username": "ADMIN ", "password": ADMIN_PASS})
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["username"] == ADMIN_USER
    assert body["user"]["is_admin"] is True
    assert body["access_token"]
    set_cookie = r.headers["set-cookie"]
    assert COOKIE_NAME in set_cookie and "HttpOnly" in set_cookie
    assert "samesite=strict" in set_cookie.lower()

    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["username"] == ADMIN_USER


def test_bearer_token_works_without_cookie(client: TestClient) -> None:
    token = client.post("/api/auth/login", json={"username": ADMIN_USER, "password": ADMIN_PASS}).json()["access_token"]
    client.cookies.clear()
    assert client.get("/api/auth/me").status_code == 401
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_bad_credentials(client: TestClient) -> None:
    r = client.post("/api/auth/login", json={"username": ADMIN_USER, "password": "nope-nope"})
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"username": "ghost", "password": "whatever1"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid username or password"


def test_login_rate_limit(client: TestClient) -> None:
    for _ in range(3):
        assert (
            client.post("/api/auth/login", json={"username": ADMIN_USER, "password": "wrong-pass"}).status_code == 401
        )
    r = client.post("/api/auth/login", json={"username": ADMIN_USER, "password": ADMIN_PASS})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0


def test_unauthenticated_requests_rejected(client: TestClient) -> None:
    for path in ("/api/auth/me", "/api/requests", "/api/users", "/api/search?type=book&q=x"):
        assert client.get(path).status_code == 401, path


def test_garbage_token_rejected(client: TestClient) -> None:
    client.cookies.set(COOKIE_NAME, "not.a.jwt")
    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_cookie(admin: TestClient) -> None:
    r = admin.post("/api/auth/logout")
    assert r.status_code == 204
    assert admin.get("/api/auth/me").status_code == 401


def test_change_password_invalidates_other_sessions(admin: TestClient, client: TestClient) -> None:
    other = login(TestClient(client.app), ADMIN_USER, ADMIN_PASS)

    r = admin.post(
        "/api/auth/change-password",
        json={"current_password": "wrong-one", "new_password": "brand-new-pass"},
    )
    assert r.status_code == 400

    r = admin.post(
        "/api/auth/change-password",
        json={"current_password": ADMIN_PASS, "new_password": "brand-new-pass"},
    )
    assert r.status_code == 200
    # The session that changed the password is re-issued and keeps working...
    assert admin.get("/api/auth/me").status_code == 200
    # ...but every other session is signed out.
    assert other.get("/api/auth/me").status_code == 401
    login(TestClient(client.app), ADMIN_USER, "brand-new-pass")


def test_short_new_password_rejected(admin: TestClient) -> None:
    r = admin.post(
        "/api/auth/change-password",
        json={"current_password": ADMIN_PASS, "new_password": "short"},
    )
    assert r.status_code == 422


def test_generated_admin_password_and_persisted_secret(make_client, tmp_path, caplog) -> None:
    key_file = tmp_path / "secret.key"
    with caplog.at_level("WARNING", logger="marquee"):
        make_client(
            database_url=f"sqlite:///{tmp_path / 'gen.db'}",
            admin_password="",
            secret_key="",
            secret_key_file=str(key_file),
        )
    assert "Created admin account" in caplog.text
    assert key_file.read_text().strip()
    first_key = key_file.read_text()
    make_client(
        database_url=f"sqlite:///{tmp_path / 'gen.db'}",
        secret_key="",
        secret_key_file=str(key_file),
    )
    assert key_file.read_text() == first_key
