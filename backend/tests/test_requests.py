from __future__ import annotations

from fastapi.testclient import TestClient

DUNE_BOOK = {
    "media_type": "book",
    "book_format": "ebook",
    "title": "Dune",
    "year": 1965,
    "creator": "Frank Herbert",
    "poster_url": "https://assets.hardcover.app/dune.jpg",
    "source": "chaptarr",
    "external_id": "hc:312460",
    "notes": "EPUB if possible",
}


def test_user_creates_request(new_user) -> None:
    alice = new_user()
    r = alice.post("/api/requests", json=DUNE_BOOK)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "pending"
    assert body["requested_by"] == "alice"
    assert body["poster_url"] == DUNE_BOOK["poster_url"]
    assert body["created_at"].endswith(("Z", "+00:00"))


def test_validation(new_user) -> None:
    alice = new_user()
    assert alice.post("/api/requests", json={"media_type": "game", "title": "x"}).status_code == 422
    assert alice.post("/api/requests", json={**DUNE_BOOK, "title": "   "}).status_code == 422
    bad_poster = {"media_type": "movie", "title": "x", "poster_url": "javascript:alert(1)"}
    assert alice.post("/api/requests", json=bad_poster).status_code == 422
    blank_poster = {"media_type": "movie", "title": "Manual", "poster_url": "  "}
    r = alice.post("/api/requests", json=blank_poster)
    assert r.status_code == 201 and r.json()["poster_url"] is None


def test_duplicate_requests_rejected(new_user) -> None:
    alice = new_user()
    bob = new_user("bob", "bob-password")
    assert alice.post("/api/requests", json=DUNE_BOOK).status_code == 201

    # Same provider id from another user
    r = bob.post("/api/requests", json=DUNE_BOOK)
    assert r.status_code == 409
    assert "someone else" in r.json()["detail"]["message"]
    assert r.json()["detail"]["existing_id"] is None  # don't leak other users' request ids

    # Same title, typed manually, different case
    r = alice.post("/api/requests", json={"media_type": "book", "book_format": "ebook", "title": "dune"})
    assert r.status_code == 409
    assert r.json()["detail"]["existing_id"] is not None

    # Same title but a different media type or a different known year is fine
    assert bob.post("/api/requests", json={"media_type": "movie", "title": "Dune", "year": 2021}).status_code == 201
    assert bob.post("/api/requests", json={"media_type": "movie", "title": "Dune", "year": 1984}).status_code == 201


def test_rejected_request_can_be_requested_again(admin: TestClient, new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]
    assert admin.patch(f"/api/requests/{rid}", json={"status": "rejected"}).status_code == 200
    assert alice.post("/api/requests", json=DUNE_BOOK).status_code == 201


def test_users_only_see_their_own_requests(admin: TestClient, new_user) -> None:
    alice = new_user()
    bob = new_user("bob", "bob-password")
    a_id = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]
    bob.post("/api/requests", json={"media_type": "show", "title": "Severance"})

    assert alice.get("/api/requests").json()["total"] == 1
    assert bob.get("/api/requests").json()["total"] == 1
    assert admin.get("/api/requests").json()["total"] == 2
    assert bob.get(f"/api/requests/{a_id}").status_code == 404
    assert bob.patch(f"/api/requests/{a_id}", json={"notes": "x"}).status_code == 404
    assert bob.delete(f"/api/requests/{a_id}").status_code == 404
    # user_id filter is ignored for non-admins
    alice_id = alice.get("/api/auth/me").json()["id"]
    assert bob.get(f"/api/requests?user_id={alice_id}").json()["total"] == 1
    assert admin.get(f"/api/requests?user_id={alice_id}").json()["total"] == 1


def test_admin_updates_status_and_note(admin: TestClient, new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]

    r = admin.patch(f"/api/requests/{rid}", json={"status": "in_progress", "admin_note": "Downloading now"})
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"

    mine = alice.get(f"/api/requests/{rid}").json()
    assert mine["status"] == "in_progress"
    assert mine["admin_note"] == "Downloading now"

    r = admin.patch(f"/api/requests/{rid}", json={"status": "fulfilled"})
    assert r.json()["status"] == "fulfilled"
    assert r.json()["updated_at"] >= mine["updated_at"]

    assert admin.patch(f"/api/requests/{rid}", json={"status": "bogus"}).status_code == 422
    assert admin.patch(f"/api/requests/{rid}", json={"status": None}).status_code == 422


def test_owner_permissions(admin: TestClient, new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]

    assert alice.patch(f"/api/requests/{rid}", json={"status": "fulfilled"}).status_code == 403
    assert alice.patch(f"/api/requests/{rid}", json={"admin_note": "hi"}).status_code == 403
    r = alice.patch(f"/api/requests/{rid}", json={"notes": "Audiobook instead"})
    assert r.status_code == 200 and r.json()["notes"] == "Audiobook instead"

    admin.patch(f"/api/requests/{rid}", json={"status": "in_progress"})
    assert alice.patch(f"/api/requests/{rid}", json={"notes": "x"}).status_code == 400
    assert alice.delete(f"/api/requests/{rid}").status_code == 400
    assert admin.delete(f"/api/requests/{rid}").status_code == 204


def test_owner_can_cancel_pending(new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]
    assert alice.delete(f"/api/requests/{rid}").status_code == 204
    assert alice.get(f"/api/requests/{rid}").status_code == 404


def _seed(admin: TestClient, alice: TestClient) -> dict[str, int]:
    items = [
        {
            "media_type": "book",
            "book_format": "ebook",
            "title": "The Hobbit",
            "year": 1937,
            "creator": "J.R.R. Tolkien",
        },
        {
            "media_type": "book",
            "book_format": "audiobook",
            "title": "Project Hail Mary",
            "year": 2021,
            "creator": "Andy Weir",
        },
        {"media_type": "movie", "title": "Arrival", "year": 2016, "notes": "4K please"},
        {"media_type": "movie", "title": "The Martian", "year": 2015, "creator": "Ridley Scott"},
        {"media_type": "show", "title": "Severance", "year": 2022},
        {"media_type": "show", "title": "100% Real_Show", "year": None},
    ]
    ids = {}
    for item in items:
        ids[item["title"]] = alice.post("/api/requests", json=item).json()["id"]
    admin.patch(f"/api/requests/{ids['Arrival']}", json={"status": "fulfilled"})
    admin.patch(f"/api/requests/{ids['Severance']}", json={"status": "in_progress"})
    return ids


def _titles(client: TestClient, query: str) -> list[str]:
    r = client.get(f"/api/requests?{query}")
    assert r.status_code == 200, r.text
    return [i["title"] for i in r.json()["items"]]


def test_filters_search_and_sort(admin: TestClient, new_user) -> None:
    alice = new_user()
    _seed(admin, alice)

    assert set(_titles(alice, "media_type=book")) == {"The Hobbit", "Project Hail Mary"}
    assert set(_titles(alice, "media_type=book&media_type=show")) == {
        "The Hobbit",
        "Project Hail Mary",
        "Severance",
        "100% Real_Show",
    }
    assert _titles(alice, "status=fulfilled") == ["Arrival"]
    assert set(_titles(alice, "status=fulfilled&status=in_progress")) == {"Arrival", "Severance"}
    assert _titles(alice, "media_type=movie&status=pending") == ["The Martian"]

    # Search covers title, creator and notes, case-insensitively
    assert _titles(alice, "q=hobbit") == ["The Hobbit"]
    assert set(_titles(alice, "q=tolkien")) == {"The Hobbit"}
    assert _titles(alice, "q=4k") == ["Arrival"]
    # LIKE wildcards are treated literally
    assert _titles(alice, "q=%25") == ["100% Real_Show"]
    assert _titles(alice, "q=_") == ["100% Real_Show"]

    assert _titles(alice, "sort=title")[:3] == ["100% Real_Show", "Arrival", "Project Hail Mary"]
    assert _titles(alice, "sort=year")[0] == "Severance"
    assert _titles(alice, "sort=year")[-1] == "100% Real_Show"
    assert _titles(alice, "sort=oldest")[0] == "The Hobbit"
    assert _titles(alice, "sort=newest")[0] == "100% Real_Show"
    assert alice.get("/api/requests?sort=bogus").status_code == 422


def test_pagination(admin: TestClient, new_user) -> None:
    alice = new_user()
    _seed(admin, alice)
    r = alice.get("/api/requests?page=1&page_size=4").json()
    assert r["total"] == 6 and len(r["items"]) == 4
    r2 = alice.get("/api/requests?page=2&page_size=4").json()
    assert len(r2["items"]) == 2
    assert not {i["id"] for i in r["items"]} & {i["id"] for i in r2["items"]}


def test_stats(admin: TestClient, new_user) -> None:
    alice = new_user()
    bob = new_user("bob", "bob-password")
    _seed(admin, alice)
    bob.post("/api/requests", json={"media_type": "book", "book_format": "audiobook", "title": "Bob's Book"})

    s = alice.get("/api/requests/stats").json()
    assert s["total"] == 6
    assert s["by_status"] == {"pending": 4, "in_progress": 1, "fulfilled": 1, "rejected": 0}
    assert s["by_type"] == {"book": 2, "movie": 2, "show": 2}

    assert admin.get("/api/requests/stats").json()["total"] == 7
    assert bob.get("/api/requests/stats").json()["total"] == 1


def test_admin_can_edit_details(admin: TestClient, new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json={"media_type": "movie", "title": "arival"}).json()["id"]
    r = admin.patch(
        f"/api/requests/{rid}",
        json={"title": "Arrival", "year": 2016, "poster_url": "https://example.com/p.jpg"},
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Arrival" and r.json()["year"] == 2016


def test_book_format_required_and_only_for_books(new_user) -> None:
    alice = new_user()
    r = alice.post("/api/requests", json={"media_type": "book", "title": "Dune"})
    assert r.status_code == 422 and "ebook or audiobook" in r.text
    r = alice.post("/api/requests", json={"media_type": "movie", "title": "Dune", "book_format": "ebook"})
    assert r.status_code == 422
    assert alice.post("/api/requests", json={**DUNE_BOOK, "book_format": "paperback"}).status_code == 422


def test_ebook_and_audiobook_are_separate_requests(new_user) -> None:
    alice = new_user()
    bob = new_user("bob", "bob-password")
    r = alice.post("/api/requests", json=DUNE_BOOK)
    assert r.status_code == 201 and r.json()["book_format"] == "ebook"

    # The same book as an audiobook is a different request...
    r = bob.post("/api/requests", json={**DUNE_BOOK, "book_format": "audiobook"})
    assert r.status_code == 201 and r.json()["book_format"] == "audiobook"

    # ...but the same format again is a duplicate, and the message names the format.
    r = bob.post("/api/requests", json={**DUNE_BOOK, "book_format": "audiobook", "external_id": None})
    assert r.status_code == 409 and "(audiobook)" in r.json()["detail"]["message"]


def test_only_admin_changes_book_format(admin: TestClient, new_user) -> None:
    alice = new_user()
    rid = alice.post("/api/requests", json=DUNE_BOOK).json()["id"]
    assert alice.patch(f"/api/requests/{rid}", json={"book_format": "audiobook"}).status_code == 403
    r = admin.patch(f"/api/requests/{rid}", json={"book_format": "audiobook"})
    assert r.status_code == 200 and r.json()["book_format"] == "audiobook"
    assert admin.patch(f"/api/requests/{rid}", json={"book_format": None}).status_code == 422

    mid = alice.post("/api/requests", json={"media_type": "movie", "title": "Arrival"}).json()["id"]
    assert admin.patch(f"/api/requests/{mid}", json={"book_format": "ebook"}).status_code == 422
