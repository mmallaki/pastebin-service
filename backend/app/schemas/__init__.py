"""Pydantic schemas for API request/response validation."""

from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum

from app.constants import MAX_PASTE_SIZE


class ExpirationType(str, Enum):
    """Allowed paste expiration durations."""
    TEN_MINUTES = "10min"
    ONE_HOUR = "1hr"
    ONE_DAY = "1day"
    ONE_WEEK = "1week"
    NEVER = "never"


class PasteCreate(BaseModel):
    """Request body for creating a new paste."""
    title: str | None = Field(None, max_length=255)
    content: str = Field(..., min_length=1, max_length=MAX_PASTE_SIZE)
    language: str = Field("text", max_length=50)
    expiration: ExpirationType = ExpirationType.ONE_DAY


class PasteResponse(BaseModel):
    """API response shape for a single paste."""
    id: str
    share_key: str
    title: str | None
    content: str
    language: str
    expiration: str
    views: int
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None


class PasteCreatedResponse(PasteResponse):
    """Response for paste creation — includes the one-time delete token."""
    delete_token: str


class PasteListResponse(BaseModel):
    """Paginated list of pastes."""
    pastes: list[PasteResponse]
    total: int
    page: int
    per_page: int


class TopLanguage(BaseModel):
    """Language count entry in stats."""
    language: str
    count: int


class StatsResponse(BaseModel):
    """Paste statistics summary."""
    total_pastes: int
    active_pastes: int
    pastes_today: int
    top_languages: list[TopLanguage]
