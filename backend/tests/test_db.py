from __future__ import annotations

from sqlalchemy import create_engine, text

from .conftest import ADMIN_PASS, ADMIN_USER, login

# media_requests as created by Marquee 1.0, before book formats existed.
OLD_SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY, username VARCHAR(64) UNIQUE, password_hash VARCHAR(128),
    is_admin BOOLEAN, is_active BOOLEAN, token_version INTEGER, created_at DATETIME
);
CREATE TABLE media_requests (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    media_type VARCHAR(20), title VARCHAR(300), year INTEGER, creator VARCHAR(300), overview TEXT,
    poster_url VARCHAR(1000), source VARCHAR(32), external_id VARCHAR(100), notes TEXT,
    status VARCHAR(20), admin_note TEXT, created_at DATETIME, updated_at DATETIME
);
"""


def test_existing_database_gains_book_format(settings, make_client) -> None:
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        for stmt in filter(str.strip, OLD_SCHEMA.split(";")):
            conn.execute(text(stmt))
    engine.dispose()

    admin = login(make_client(), ADMIN_USER, ADMIN_PASS)
    r = admin.post("/api/requests", json={"media_type": "book", "book_format": "audiobook", "title": "Dune"})
    assert r.status_code == 201, r.text

    # A book request from before the upgrade has no format and still lists fine.
    with create_engine(settings.database_url).begin() as conn:
        conn.execute(
            text(
                "INSERT INTO media_requests (user_id, media_type, title, status, created_at, updated_at) "
                "VALUES (1, 'book', 'Old Book', 'pending', '2026-01-01', '2026-01-01')"
            )
        )
    items = admin.get("/api/requests").json()["items"]
    assert {i["title"]: i["book_format"] for i in items} == {"Dune": "audiobook", "Old Book": None}

    # A legacy request with no format blocks a new request for that title in either format.
    r = admin.post("/api/requests", json={"media_type": "book", "book_format": "ebook", "title": "old book"})
    assert r.status_code == 409
