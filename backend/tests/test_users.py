from __future__ import annotations

from fastapi.testclient import TestClient

from .conftest import login


def test_admin_creates_and_lists_users(admin: TestClient) -> None:
    r = admin.post("/api/users", json={"username": "Bob.Smith", "password": "bob-password"})
    assert r.status_code == 201
    assert r.json()["username"] == "bob.smith"
    assert r.json()["is_admin"] is False

    users = admin.get("/api/users").json()
    assert {u["username"] for u in users} == {"admin", "bob.smith"}
    assert all("request_count" in u for u in users)
    assert all("password_hash" not in u for u in users)


def test_duplicate_and_invalid_usernames(admin: TestClient) -> None:
    assert admin.post("/api/users", json={"username": "bob", "password": "password1"}).status_code == 201
    r = admin.post("/api/users", json={"username": "BOB", "password": "password1"})
    assert r.status_code == 409
    for bad in ("a", "has space", "-leading", "x" * 40):
        assert admin.post("/api/users", json={"username": bad, "password": "password1"}).status_code == 422
    assert admin.post("/api/users", json={"username": "carol", "password": "short"}).status_code == 422


def test_non_admin_cannot_manage_users(new_user) -> None:
    alice = new_user()
    assert alice.get("/api/users").status_code == 403
    assert alice.post("/api/users", json={"username": "eve", "password": "password1"}).status_code == 403
    assert alice.patch("/api/users/1", json={"is_admin": True}).status_code == 403
    assert alice.delete("/api/users/1").status_code == 403


def test_promote_user_to_admin(admin: TestClient, new_user) -> None:
    alice = new_user()
    alice_id = alice.get("/api/auth/me").json()["id"]
    r = admin.patch(f"/api/users/{alice_id}", json={"is_admin": True})
    assert r.status_code == 200 and r.json()["is_admin"] is True
    assert alice.get("/api/users").status_code == 200


def test_deactivate_user_signs_them_out(admin: TestClient, new_user, client: TestClient) -> None:
    alice = new_user()
    alice_id = alice.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/users/{alice_id}", json={"is_active": False}).status_code == 200
    assert alice.get("/api/auth/me").status_code == 401
    r = TestClient(client.app).post("/api/auth/login", json={"username": "alice", "password": "alice-password"})
    assert r.status_code == 401

    assert admin.patch(f"/api/users/{alice_id}", json={"is_active": True}).status_code == 200
    login(TestClient(client.app), "alice", "alice-password")


def test_admin_resets_password(admin: TestClient, new_user, client: TestClient) -> None:
    alice = new_user()
    alice_id = alice.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/users/{alice_id}", json={"password": "reset-password"}).status_code == 200
    assert alice.get("/api/auth/me").status_code == 401
    login(TestClient(client.app), "alice", "reset-password")


def test_admin_cannot_lock_themselves_out(admin: TestClient) -> None:
    me = admin.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/users/{me}", json={"is_admin": False}).status_code == 400
    assert admin.patch(f"/api/users/{me}", json={"is_active": False}).status_code == 400
    assert admin.delete(f"/api/users/{me}").status_code == 400


def test_last_admin_protected_but_second_admin_can_be_removed(admin: TestClient, new_user) -> None:
    other_admin = new_user("root2", "root2-password", is_admin=True)
    other_id = other_admin.get("/api/auth/me").json()["id"]
    first_id = admin.get("/api/auth/me").json()["id"]

    # With two admins, one can demote the other...
    assert admin.patch(f"/api/users/{other_id}", json={"is_admin": False}).status_code == 200
    # ...and the remaining admin still can't remove themselves.
    assert admin.patch(f"/api/users/{first_id}", json={"is_admin": False}).status_code == 400


def test_delete_user_removes_their_requests(admin: TestClient, new_user) -> None:
    alice = new_user()
    alice_id = alice.get("/api/auth/me").json()["id"]
    assert (
        alice.post("/api/requests", json={"media_type": "book", "book_format": "ebook", "title": "Dune"}).status_code
        == 201
    )
    assert admin.get("/api/requests").json()["total"] == 1

    assert admin.delete(f"/api/users/{alice_id}").status_code == 204
    assert admin.get("/api/requests").json()["total"] == 0
    assert admin.delete(f"/api/users/{alice_id}").status_code == 404
