"""REST API endpoints for paste CRUD, sharing, stats, and metadata."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import SUPPORTED_LANGUAGES
from app.core import settings
from app.core.database import get_db
from app.schemas import (
    PasteCreate, PasteCreatedResponse, PasteResponse,
    PasteListResponse, StatsResponse
)
from app.services import PasteService

router = APIRouter()


@router.post("/pastes", response_model=PasteCreatedResponse, status_code=201)
async def create_paste(
    paste_data: PasteCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Create a new paste. Returns a delete_token for later deletion."""
    service = PasteService(db)
    paste = await service.create_paste(paste_data)
    return paste.to_dict(include_delete_token=True)


@router.get("/pastes/{paste_id}", response_model=PasteResponse)
async def get_paste(
    paste_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve a paste by ID."""
    service = PasteService(db)
    paste = await service.get_paste(paste_id)

    if not paste:
        raise HTTPException(status_code=404, detail="Paste not found")

    return paste.to_dict()


@router.get("/view/{share_key}", response_model=PasteResponse)
async def get_paste_by_key(
    share_key: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Retrieve a paste by share key."""
    service = PasteService(db)
    paste = await service.get_paste_by_share_key(share_key)

    if not paste:
        raise HTTPException(status_code=404, detail="Paste not found")

    return paste.to_dict()


@router.delete("/pastes/{paste_id}", status_code=204)
async def delete_paste(
    paste_id: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a paste by ID.

    Authorized with the paste's delete token (X-Delete-Token, returned at
    creation) or the service-wide admin key (X-Admin-Key, used by the bot).
    """
    service = PasteService(db)
    paste = await service.get_paste(paste_id)

    if not paste:
        raise HTTPException(status_code=404, detail="Paste not found")

    token = request.headers.get("X-Delete-Token", "")
    admin_key = request.headers.get("X-Admin-Key", "")
    token_ok = (
        bool(paste.delete_token)
        and secrets.compare_digest(token.encode(), paste.delete_token.encode())
    )
    admin_ok = (
        bool(settings.ADMIN_API_KEY)
        and secrets.compare_digest(admin_key.encode(), settings.ADMIN_API_KEY.encode())
    )
    if not (token_ok or admin_ok):
        raise HTTPException(status_code=403, detail="Missing or invalid delete token")

    deleted = await service.delete_paste(paste_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Paste not found")


@router.get("/pastes", response_model=PasteListResponse)
async def list_pastes(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    language: str | None = None,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List pastes with optional filters and pagination."""
    service = PasteService(db)
    pastes, total = await service.list_pastes(
        page=page,
        per_page=per_page,
        language=language,
        search=search,
    )

    return {
        "pastes": [p.to_dict() for p in pastes],
        "total": total,
        "page": page,
        "per_page": per_page,
    }


@router.get("/stats", response_model=StatsResponse)
async def get_stats(db: AsyncSession = Depends(get_db)) -> dict:
    """Get aggregate paste statistics."""
    service = PasteService(db)
    return await service.get_stats()


@router.get("/languages")
async def get_supported_languages() -> dict:
    """Return list of supported languages."""
    return {"languages": SUPPORTED_LANGUAGES}
