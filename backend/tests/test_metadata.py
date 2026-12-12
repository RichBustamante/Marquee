from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from app.metadata import MetadataNotConfigured, MetadataService
from app.models import BookFormat, MediaType

from .conftest import (
    ADMIN_PASS,
    ADMIN_USER,
    CHAPTARR_KEY,
    CHAPTARR_URL,
    JELLYSEERR_KEY,
    JELLYSEERR_URL,
    fake_upstream,
    login,
)


def _service(handler=fake_upstream, **overrides) -> MetadataService:
    kwargs = {
        "jellyseerr_url": JELLYSEERR_URL,
        "jellyseerr_api_key": JELLYSEERR_KEY,
        "chaptarr_url": CHAPTARR_URL,
        "chaptarr_api_key": CHAPTARR_KEY,
        **overrides,
    }
    return MetadataService(transport=httpx.MockTransport(handler), **kwargs)


def _recording() -> tuple[list[httpx.Request], object]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return fake_upstream(request)

    return seen, handler


async def test_movies_from_jellyseerr() -> None:
    seen, handler = _recording()
    svc = _service(handler)
    results = await svc.search(MediaType.MOVIE, "dune")
    await svc.aclose()

    # People and shows are filtered out; page 2 is read because page 1 had few movies.
    assert [(r.title, r.year) for r in results] == [("Dune", 2021), ("Dune", None), ("Dune: Part Two", 2024)]
    dune = results[0]
    assert dune.source == "jellyseerr" and dune.external_id == "movie/438631"
    assert dune.poster_url == "https://image.tmdb.org/t/p/w500/d5NXSklXo0qyIYkgV94XAgMIckC.jpg"
    assert dune.overview == "Paul Atreides travels to Arrakis."
    assert results[1].poster_url is None and results[1].overview is None
    assert [r.url.params["page"] for r in seen] == ["1", "2"]
    assert seen[0].headers["x-api-key"] == JELLYSEERR_KEY
    assert "jelly-key" not in str(seen[0].url)


async def test_shows_from_jellyseerr() -> None:
    svc = _service()
    results = await svc.search(MediaType.SHOW, "thrones", limit=1)
    await svc.aclose()
    assert len(results) == 1
    got = results[0]
    assert got.title == "Game of Thrones" and got.year == 2011 and got.external_id == "tv/1399"


async def test_jellyseerr_query_is_strictly_encoded() -> None:
    seen, handler = _recording()
    svc = _service(handler, jellyseerr_url=JELLYSEERR_URL + "/api/v1/")
    await svc.search(MediaType.MOVIE, "Ocean's Eleven (2001)!")
    await svc.aclose()
    raw = seen[0].url.raw_path.decode()
    # A pasted /api/v1 suffix is tolerated, spaces are %20 and reserved characters are escaped.
    assert raw.startswith("/api/v1/search?query=Ocean%27s%20Eleven%20%282001%29%21&page=1")


async def test_books_from_chaptarr_with_ebook_fallback() -> None:
    seen, handler = _recording()
    svc = _service(handler)
    results = await svc.search(MediaType.BOOK, "dune", book_format=BookFormat.EBOOK)
    await svc.aclose()

    # The ebook-scoped lookup comes back empty, so an unscoped lookup follows.
    assert [r.url.params.get("mediaType") for r in seen] == ["ebook", None]
    assert seen[0].headers["x-api-key"] == CHAPTARR_KEY
    # The duplicate format row of the same book is collapsed.
    assert [r.title for r in results] == ["Dune", "Dune Messiah", "Children of Dune"]
    dune, messiah, children = results
    assert dune.source == "chaptarr" and dune.external_id == "hc:312460"
    assert dune.book_format is BookFormat.EBOOK
    assert dune.creator == "Frank Herbert" and dune.year == 1965
    assert dune.poster_url == "https://assets.hardcover.app/dune.jpg"
    assert messiah.poster_url == "https://assets.hardcover.app/messiah.jpg"  # the "cover" image wins
    assert children.poster_url is None and children.creator is None  # relative Chaptarr path is not usable


async def test_audiobook_lookup_is_scoped() -> None:
    seen, handler = _recording()
    svc = _service(handler)
    results = await svc.search(MediaType.BOOK, "dune", book_format=BookFormat.AUDIOBOOK)
    await svc.aclose()
    assert [r.url.params.get("mediaType") for r in seen] == ["audiobook"]
    assert results[0].book_format is BookFormat.AUDIOBOOK


async def test_unconfigured_provider_raises() -> None:
    svc = _service(jellyseerr_api_key="", chaptarr_url="")
    assert svc.providers == {"book": None, "movie": None, "show": None}
    for media_type in MediaType:
        try:
            await svc.search(media_type, "dune")
        except MetadataNotConfigured as exc:
            assert exc.provider == ("Chaptarr" if media_type is MediaType.BOOK else "Jellyseerr")
        else:  # pragma: no cover
            raise AssertionError("expected MetadataNotConfigured")
    await svc.aclose()


async def test_empty_query_short_circuits() -> None:
    svc = _service(lambda r: httpx.Response(500))
    assert await svc.search(MediaType.BOOK, "   ") == []
    await svc.aclose()


def test_search_endpoint(admin: TestClient) -> None:
    r = admin.get("/api/search", params={"type": "book", "format": "audiobook", "q": "dune"})
    assert r.status_code == 200
    assert r.json()[0]["title"] == "Dune" and r.json()[0]["book_format"] == "audiobook"
    assert admin.get("/api/search", params={"type": "book", "format": "pdf", "q": "x"}).status_code == 422
    assert admin.get("/api/search", params={"type": "podcast", "q": "x"}).status_code == 422
    assert admin.get("/api/search", params={"type": "book", "q": ""}).status_code == 422
    # format is ignored for movies and shows
    r = admin.get("/api/search", params={"type": "movie", "format": "ebook", "q": "dune"})
    assert r.status_code == 200 and r.json()[0]["book_format"] is None
    assert admin.get("/api/search/providers").json() == {
        "book": "chaptarr",
        "movie": "jellyseerr",
        "show": "jellyseerr",
    }


def test_search_endpoint_not_configured_returns_503(make_client) -> None:
    client = login(make_client(jellyseerr_url="", chaptarr_api_key=""), ADMIN_USER, ADMIN_PASS)
    r = client.get("/api/search", params={"type": "movie", "q": "dune"})
    assert r.status_code == 503 and "Jellyseerr" in r.json()["detail"]
    r = client.get("/api/search", params={"type": "book", "q": "dune"})
    assert r.status_code == 503 and "Chaptarr" in r.json()["detail"]
    assert client.get("/api/search/providers").json() == {"book": None, "movie": None, "show": None}


def test_search_endpoint_upstream_failure_returns_502(make_client) -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    client = login(make_client(transport=httpx.MockTransport(boom)), ADMIN_USER, ADMIN_PASS)
    r = client.get("/api/search", params={"type": "movie", "q": "dune"})
    assert r.status_code == 502
    assert "manually" in r.json()["detail"]


def test_search_endpoint_upstream_http_error(make_client) -> None:
    client = login(
        make_client(transport=httpx.MockTransport(lambda r: httpx.Response(503))),
        ADMIN_USER,
        ADMIN_PASS,
    )
    assert client.get("/api/search", params={"type": "show", "q": "x"}).status_code == 502
    assert client.get("/api/search", params={"type": "book", "q": "x"}).status_code == 502


def test_search_endpoint_bad_api_key_returns_502(make_client) -> None:
    client = login(make_client(jellyseerr_api_key="wrong"), ADMIN_USER, ADMIN_PASS)
    assert client.get("/api/search", params={"type": "movie", "q": "dune"}).status_code == 502


def test_chaptarr_unexpected_payload_returns_502(make_client) -> None:
    client = login(
        make_client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"message": "busy"}))),
        ADMIN_USER,
        ADMIN_PASS,
    )
    assert client.get("/api/search", params={"type": "book", "q": "x"}).status_code == 502
