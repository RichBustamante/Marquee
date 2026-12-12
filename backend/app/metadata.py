"""Title + poster lookup through your own self-hosted services.

* Movies and shows -> Jellyseerr (``MRM_JELLYSEERR_URL`` + ``MRM_JELLYSEERR_API_KEY``)
* Ebooks and audiobooks -> Chaptarr (``MRM_CHAPTARR_URL`` + ``MRM_CHAPTARR_API_KEY``)

API keys are only ever sent from the server, in the ``X-Api-Key`` header; they never
reach the browser or appear in a URL.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote, urlencode

import httpx

from .models import BookFormat, MediaType
from .schemas import MetadataResult

log = logging.getLogger(__name__)

TMDB_IMAGE = "https://image.tmdb.org/t/p/w500{path}"
JELLYSEERR_MAX_PAGES = 2


class MetadataError(Exception):
    """Raised when an upstream provider fails."""


class MetadataNotConfigured(MetadataError):
    """Raised when the provider for a media type has no URL or API key set."""

    def __init__(self, provider: str) -> None:
        super().__init__(f"{provider} is not configured")
        self.provider = provider


def _year(value: Any) -> int | None:
    if value is None:
        return None
    m = re.match(r"^\s*(\d{4})", str(value))
    return int(m.group(1)) if m else None


def _base_url(url: str) -> str:
    url = url.strip().rstrip("/")
    # Accept a pasted API URL as well as the plain server URL.
    return re.sub(r"/api(/v1)?$", "", url)


def _absolute_http(url: Any) -> str | None:
    if isinstance(url, str) and re.match(r"^https?://", url, re.IGNORECASE):
        return url
    return None


def _query(params: dict[str, Any]) -> str:
    # Encode spaces as %20 and reserved characters too: Jellyseerr's request
    # validator rejects '+' for spaces and unencoded characters such as ' ( ) !.
    return urlencode({k: v for k, v in params.items() if v is not None}, quote_via=quote, safe="")


class MetadataService:
    def __init__(
        self,
        jellyseerr_url: str = "",
        jellyseerr_api_key: str = "",
        chaptarr_url: str = "",
        chaptarr_api_key: str = "",
        timeout: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.jellyseerr_url = _base_url(jellyseerr_url)
        self.jellyseerr_api_key = jellyseerr_api_key.strip()
        self.chaptarr_url = _base_url(chaptarr_url)
        self.chaptarr_api_key = chaptarr_api_key.strip()
        self._client = httpx.AsyncClient(
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
            headers={"User-Agent": "Marquee/1.0 (self-hosted media request manager)", "Accept": "application/json"},
        )

    @property
    def jellyseerr_configured(self) -> bool:
        return bool(self.jellyseerr_url and self.jellyseerr_api_key)

    @property
    def chaptarr_configured(self) -> bool:
        return bool(self.chaptarr_url and self.chaptarr_api_key)

    @property
    def providers(self) -> dict[str, str | None]:
        """Lookup provider per media type, or ``None`` when it isn't configured."""
        jelly = "jellyseerr" if self.jellyseerr_configured else None
        return {
            MediaType.BOOK.value: "chaptarr" if self.chaptarr_configured else None,
            MediaType.MOVIE.value: jelly,
            MediaType.SHOW.value: jelly,
        }

    async def aclose(self) -> None:
        await self._client.aclose()

    async def search(
        self,
        media_type: MediaType,
        query: str,
        limit: int = 12,
        book_format: BookFormat | None = None,
    ) -> list[MetadataResult]:
        query = query.strip()
        if not query:
            return []
        if media_type is MediaType.BOOK:
            if not self.chaptarr_configured:
                raise MetadataNotConfigured("Chaptarr")
        elif not self.jellyseerr_configured:
            raise MetadataNotConfigured("Jellyseerr")
        try:
            if media_type is MediaType.BOOK:
                results = await self._chaptarr(query, limit, book_format)
            else:
                results = await self._jellyseerr(query, media_type, limit)
        except httpx.HTTPError as exc:
            log.warning("Metadata lookup failed for %s %r: %s", media_type.value, query, exc)
            raise MetadataError(str(exc)) from exc
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            log.warning("Unexpected metadata response for %s %r: %s", media_type.value, query, exc)
            raise MetadataError("Unexpected response from metadata provider") from exc
        return results[:limit]

    async def _get_json(self, url: str, api_key: str) -> Any:
        resp = await self._client.get(url, headers={"X-Api-Key": api_key})
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------ Jellyseerr

    async def _jellyseerr(self, query: str, media_type: MediaType, limit: int) -> list[MetadataResult]:
        # Jellyseerr's search mixes movies, shows and people (20 per page), so
        # filter by type and read a second page if the first has too few matches.
        kind = "movie" if media_type is MediaType.MOVIE else "tv"
        out: list[MetadataResult] = []
        page, total_pages = 1, 1
        while page <= min(total_pages, JELLYSEERR_MAX_PAGES) and len(out) < limit:
            data = await self._get_json(
                f"{self.jellyseerr_url}/api/v1/search?{_query({'query': query, 'page': page})}",
                self.jellyseerr_api_key,
            )
            total_pages = int(data.get("totalPages") or 1)
            for item in data.get("results", []):
                if item.get("mediaType") != kind or item.get("id") is None:
                    continue
                title = item.get("title") if kind == "movie" else item.get("name")
                if not title:
                    continue
                date = item.get("releaseDate") if kind == "movie" else item.get("firstAirDate")
                poster = item.get("posterPath")
                out.append(
                    MetadataResult(
                        media_type=media_type,
                        source="jellyseerr",
                        external_id=f"{kind}/{item['id']}",
                        title=title,
                        year=_year(date),
                        overview=item.get("overview") or None,
                        poster_url=TMDB_IMAGE.format(path=poster) if poster else None,
                    )
                )
            page += 1
        return out

    # ------------------------------------------------------------ Chaptarr

    async def _chaptarr_lookup(self, query: str, book_format: BookFormat | None) -> list[dict[str, Any]]:
        params = {"term": query, "mediaType": book_format.value if book_format else None}
        data = await self._get_json(f"{self.chaptarr_url}/api/v1/book/lookup?{_query(params)}", self.chaptarr_api_key)
        if not isinstance(data, list):
            raise ValueError("Chaptarr book lookup did not return a list")
        return data

    async def _chaptarr(self, query: str, limit: int, book_format: BookFormat | None) -> list[MetadataResult]:
        rows = await self._chaptarr_lookup(query, book_format)
        if not rows and book_format is not None:
            # Some Chaptarr versions tag every remote lookup result as an audiobook,
            # so a format-scoped lookup comes back empty. The title, author and
            # cover are the same for both formats, so search without the scope.
            rows = await self._chaptarr_lookup(query, None)

        out: list[MetadataResult] = []
        seen: set[str] = set()
        for book in rows:
            title = book.get("title")
            book_id = book.get("foreignBookId") or book.get("titleSlug")
            if not title or not book_id:
                continue
            book_id = str(book_id)
            # An unscoped lookup returns one row per format; keep one per book.
            if book_id in seen:
                continue
            seen.add(book_id)
            author = (book.get("author") or {}).get("authorName")
            out.append(
                MetadataResult(
                    media_type=MediaType.BOOK,
                    book_format=book_format,
                    source="chaptarr",
                    external_id=book_id,
                    title=title,
                    year=_year(book.get("releaseDate")),
                    creator=author or None,
                    overview=book.get("overview") or None,
                    poster_url=self._chaptarr_cover(book),
                )
            )
            if len(out) >= limit:
                break
        return out

    @staticmethod
    def _chaptarr_cover(book: dict[str, Any]) -> str | None:
        # Only use covers hosted by the metadata source. Chaptarr's own
        # /MediaCover paths are relative and need its API key, so the browser
        # can't load them.
        if cover := _absolute_http(book.get("remoteCover")):
            return cover
        images = book.get("images") or []
        images = sorted(images, key=lambda i: (i or {}).get("coverType") != "cover")
        for image in images:
            for key in ("remoteUrl", "url"):
                if cover := _absolute_http((image or {}).get(key)):
                    return cover
        return None
