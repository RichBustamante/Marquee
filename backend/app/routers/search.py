from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from ..deps import get_current_user, get_metadata
from ..metadata import MetadataError, MetadataNotConfigured, MetadataService
from ..models import BookFormat, MediaType, User
from ..schemas import MetadataResult

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=list[MetadataResult])
async def search_media(
    type: MediaType = Query(..., description="book, movie or show"),
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(12, ge=1, le=30),
    format: BookFormat | None = Query(None, description="Books only: ebook or audiobook"),
    metadata: MetadataService = Depends(get_metadata),
    _user: User = Depends(get_current_user),
) -> list[MetadataResult]:
    try:
        return await metadata.search(type, q, limit, book_format=format if type is MediaType.BOOK else None)
    except MetadataNotConfigured as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Title lookup isn't set up yet: an admin needs to connect {exc.provider}. "
            "You can still enter the title manually.",
        ) from exc
    except MetadataError as exc:
        raise HTTPException(
            status_code=502,
            detail="Couldn't reach the title lookup service. You can still enter the title manually.",
        ) from exc


@router.get("/providers", response_model=dict[str, str | None])
def providers(
    metadata: MetadataService = Depends(get_metadata),
    _user: User = Depends(get_current_user),
) -> dict[str, str | None]:
    return metadata.providers
